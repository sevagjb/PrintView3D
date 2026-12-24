# Security

PrintView3D opens files from the internet (models, ZIP packages, G-code), so its safety matters.

## Reporting a problem

Please **don't open a public issue** for a security problem. Report it privately instead:
on GitHub, open the **Security** tab of this repository and click **Report a vulnerability**.
You'll get an answer within a week. Once it is fixed, the release notes thank you (unless you'd
rather not be named).

Only the newest version gets security fixes; the program can update itself (Settings → Updates).

## How PrintView3D protects you

- **Works offline.** It only connects to GitHub to check for updates, when you allow it
  ([details](README.md#updates-and-privacy)).
- **Updates** are downloaded only from this project's GitHub releases, and installed only when
  their SHA-256 fingerprint matches the one GitHub publishes.
- **Files are only read, never run.** ZIP packages are size-checked before anything is unpacked
  (no "ZIP bombs") and can't write outside PrintView3D's own cache folder. 3MF and FreeCAD files
  get the same size checks. A glTF or OBJ file can only use data and material files from its own folder.
- **Previews in File Explorer and Finder** check every size and position they read and soon give up on a
  file that asks for too much work, because they run for every file in a folder you open.
- **Broken models**, with points at impossible places, get a clear message instead of being drawn.
- **FreeCAD and STEP files** are converted by your installed FreeCAD, so they deserve the same
  trust as opening them in FreeCAD. PrintView3D asks first when such a file came from the internet, and
  does not let a FreeCAD older than 1.1.2, which has known security holes, open FreeCAD documents.
- **Slicers and FreeCAD** are never picked automatically from Downloads, the Desktop or the current
  folder, where a web page could have put a file.
- **Computers with several users:** a double-clicked file goes to the window that is already open only
  after both sides have proved that they belong to you.
- **The downloads** are built by GitHub Actions from this repository, from fixed versions that are each
  checked by SHA-256. They are not code-signed yet
  ([status](README.md#code-signing-policy)), so Windows and macOS may warn at the first start.

What a security review of 0.32.0 found, and in which release each item was fixed:
[SECURITY_HARDENING.md](SECURITY_HARDENING.md).
