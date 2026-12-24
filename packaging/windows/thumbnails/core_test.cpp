// Test for thumbcore on any system:  core_test <file> <out-file> [size]
// Writes the embedded picture (PNG/JPEG) or, for STL, a PAM image (RGBA).
//   core_test --damaged <rounds> <file>...
// Tries randomly damaged copies of the files (always the same ones). Only useful when built with
// the compiler's checks (-fsanitize=address,undefined), which stop the program at the first mistake.
#include "thumbcore.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <random>
#include <string>

static std::vector<uint8_t> read_file(const char* path) {
    std::ifstream f(path, std::ios::binary);
    return std::vector<uint8_t>((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
}

static void try_all(const std::vector<uint8_t>& data) {
    // A copy of exactly this size, so that reading one byte too far is noticed.
    std::vector<uint8_t> exact(data.begin(), data.end());
    pv3d::MemorySource src(exact.data(), exact.size());
    std::vector<uint8_t> out;
    std::vector<float> xyz;
    std::vector<std::string> names;
    switch (pv3d::detect(src)) {
    case pv3d::Kind::Zip:
        pv3d::zip_thumbnail(src, out);
        if (pv3d::zip_names(src, names))
            for (size_t i = 0; i < names.size() && i < 4; ++i) pv3d::zip_read(src, names[i], out, 1u << 20);
        break;
    case pv3d::Kind::Gcode: pv3d::gcode_thumbnail(src, out); break;
    case pv3d::Kind::Stl:
        pv3d::render_stl(src, 32, out);
        if (pv3d::stl_triangles(src, xyz)) pv3d::render_triangles(xyz.data(), xyz.size() / 9, 32, out);
        break;
    default: break;
    }
}

static int damaged(int rounds, int files, char** paths) {
    std::mt19937 rng(1);
    auto below = [&](size_t n) { return size_t(rng() % n); };
    static const uint32_t edges[] = {0, 1, 0x7f, 0xff, 0xffff, 0x7fffffff, 0x80000000, 0xffffffff, 0x7f800000, 0x7fc00000};
    for (int k = 0; k < files; ++k) {
        const std::vector<uint8_t> whole = read_file(paths[k]);
        if (whole.size() < 8) return 2;
        try_all(whole);
        for (int r = 0; r < rounds; ++r) {
            std::vector<uint8_t> d = whole;
            if (below(4) == 0) d.resize(1 + below(d.size()));
            for (size_t n = 1 + below(6); n > 0 && d.size() >= 8; --n) {
                // Half of them near the start or the end, where the sizes and lists are.
                size_t span = std::min<size_t>(d.size() - 4, 400), at = below(d.size() - 4);
                if (below(4) == 0) at = below(span + 1);
                else if (below(3) == 0) at = d.size() - 4 - below(span + 1);
                if (below(2)) { d[at] = uint8_t(rng()); continue; }
                uint32_t v = edges[below(sizeof edges / sizeof *edges)];
                for (size_t i = 0, len = below(2) ? 4 : 2; i < len; ++i) d[at + i] = uint8_t(v >> (8 * i));
            }
            try_all(d);
        }
    }
    std::printf("%d damaged copies of %d files: no mistakes found\n", rounds * files, files);
    return 0;
}

int main(int argc, char** argv) {
    if (argc > 3 && std::string(argv[1]) == "--damaged") return damaged(std::atoi(argv[2]), argc - 3, argv + 3);
    if (argc < 3) { std::fprintf(stderr, "usage: core_test <file> <out> [size]\n"); return 2; }
    std::vector<uint8_t> data = read_file(argv[1]);
    pv3d::MemorySource src(data.data(), data.size());
    int size = argc > 3 ? std::atoi(argv[3]) : 256;
    std::vector<uint8_t> out;
    const char* kinds[] = {"unknown", "zip", "gcode", "stl"};
    pv3d::Kind k = pv3d::detect(src);
    bool ok = false;
    std::FILE* o = std::fopen(argv[2], "wb");
    if (k == pv3d::Kind::Zip) ok = pv3d::zip_thumbnail(src, out);
    if (k == pv3d::Kind::Gcode) ok = pv3d::gcode_thumbnail(src, out);
    if (k == pv3d::Kind::Stl) {
        ok = pv3d::render_stl(src, size, out);
        if (ok) std::fprintf(o, "P7\nWIDTH %d\nHEIGHT %d\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n", size, size);
    }
    if (ok) std::fwrite(out.data(), 1, out.size(), o);
    std::fclose(o);
    std::printf("%s: %s, %s, %zu bytes\n", argv[1], kinds[int(k)], ok ? "OK" : "no thumbnail", out.size());
    return ok ? 0 : 1;
}
