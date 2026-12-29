---
hide:
  - navigation
---

# PrintView3D

<p class="pv-lead">Een snelle, gratis viewer voor <b>STL</b>-, <b>3MF</b>-, <b>G-code</b>-, <b>FreeCAD</b>-, <b>STEP</b>-,
<b>OBJ</b>-, <b>PLY</b>- en <b>glTF</b>-bestanden op <b>Windows</b>, <b>Linux</b> en <b>macOS</b>, met één knop
die het bestand in <b>je eigen slicer</b> opent.</p>

[Downloaden :material-download:](https://github.com/sevagjb/PrintView3D/releases/latest){ .md-button .md-button--primary }
[Zo installeer je het](install.md){ .md-button }
[Broncode op GitHub :material-github:](https://github.com/sevagjb/PrintView3D){ .md-button }

![PrintView3D met een geslicete vaas, de laagschuif op 60 %](screenshot-gcode.png)

Microsoft is gestopt met de app **3D Viewer**, en Linux heeft nooit een goede gehad. PrintView3D vult dat
gat, gemaakt voor mensen die 3D-printen: het toont modellen *en* geslicete G-code, geeft de afmetingen,
printtijd en het filamentverbruik, en stuurt het bestand met één klik naar Creality Print, OrcaSlicer,
Bambu Studio, PrusaSlicer, Cura en andere. Ontwerp je in FreeCAD? Open het `.FCStd`-bestand en stuur het
direct als model naar je slicer, zonder eerst een STL te exporteren.

## Nieuw: meerdere platen, van vlak tot vlak, van gat tot gat, je eigen werkbalk, controleren en meten

**Nieuw in 0.36: meer bestanden openen zoals het hoort.** Geslicete bestanden met meerdere platen houden hun
afbeelding, printtijd en filament als je een andere plaat kiest. Heel donkere kleuren in glTF, PLY-bestanden met
extra lijsten, OBJ-bestanden met notities en G-code zonder spaties zien er nu goed uit. Op macOS kan elke app je
slicer zijn. [Alle wijzigingen](https://github.com/sevagjb/PrintView3D/blob/main/CHANGELOG.nl.md)

**Nieuw in 0.35: geslicete bestanden uit Bambu Studio.** Een `.gcode.3mf` opent met zijn printpaden, lagen,
printtijd en afbeelding, en G-code uit Bambu Studio heeft nu zijn kleuren. Verder een lange lijst
verbeteringen, en Controleren en de laagschuif zijn sneller.

**Nieuw in 0.33: projecten met meerdere platen, en `.bgcode`.** Elke plaat van een 3MF-project uit Bambu
Studio, OrcaSlicer of Creality Print staat op zijn eigen plek, met zijn nummer, of kies er één om die
apart te zien. De binaire G-code van Prusa (`.bgcode`) opent zoals elke andere G-code.
[Hoe het werkt](use.md#3mf-projects-with-several-plates)

![Een project met vier platen, genummerd van 1 tot 4, en de lijst Platen in het zijpaneel](screenshot-plates.png)

**Veiliger met bestanden van anderen.** De versies 0.32.1 tot en met 0.34.0 brengen de verbeteringen uit een
beveiligingscontrole: grenzen voor schadelijke bestanden, een vraag voordat een FreeCAD- of STEP-bestand van
internet wordt omgezet, en vaste, gecontroleerde onderdelen in elke download.
[Wat er is gedaan (Engels)](https://github.com/sevagjb/PrintView3D/blob/main/SECURITY.md)

**Nieuw in 0.32: meten tussen vlakken.** Klik op twee platte vlakken in plaats van punten: evenwijdige
vlakken geven de afstand ertussen, andere de hoek, ook als ze elkaar niet raken. Gemaakt voor modellen
zonder nette hoek om op te klikken, zoals afgeronde randen, slechte exports en scans.
[Hoe het werkt](inspect.md#faces)

![Een blok met afgeronde randen: de hoogte (20 mm) en diepte (24 mm) van de richel, elk gemeten door twee vlakken aan te klikken, die oplichten](assets/inside/measure-faces.nl.png)

**Nieuw in 0.31: meet van gat tot gat.** Meet een gat als cirkel, en het middelpunt wordt een punt om
naar te springen: meet van middelpunt tot middelpunt, of van een gat tot een hoek of rand. Ook nieuw:
klik met rechts op een punt om de meting te verwijderen, metingen blijven als je Meten uitzet,
Vereenvoudigd Chinees, en sneller starten op Windows. [Hoe het werkt](inspect.md#measure)

![De inlaat en een schroefgat van een pomphuis gemeten als cirkels, en de afstand tussen hun middelpunten met ΔX ΔY ΔZ](assets/inside/measure-centres.nl.png)

**Nieuw in 0.30: je eigen werkbalk.** Verberg de knoppen die je niet gebruikt, maak de weergaveknoppen
korter tot een naam, een toets of een pictogram, en voeg ze samen tot één groep. Verborgen knoppen
houden hun toets, en alles blijft in het **☰**-menu. [Hoe het werkt](use.md#toolbar-buttons)

![Instellingen → Werkbalk: knoppen uit, kortere namen en een samengevoegde groep, meteen te zien op de werkbalk](assets/toolbar-settings.gif)

**Nieuw in 0.29: Controleren voor het printen.** Eén klik kleurt wat bij het printen problemen kan
geven: overhangen, wanden dunner dan je nozzle, gaten, verwarde randen, binnenstebuiten gekeerde
vlakken en losse delen, elk met een aantal. Ook nieuw: millimeter of inch, je eigen sneltoetsen, een
hele map openen, en Meten springt nu naar de omtrek van een snede, zodat je wanden in het model kunt
meten.

![Model controleren: de overhangen in een pomphuis in rood, een dunne wand in oranje](assets/inside/check.nl.png)

**Nieuw in 0.28: Meten.** Klik op twee punten voor een afstand (met ΔX ΔY ΔZ), op drie voor een hoek of
voor de diameter van een gat. Punten springen naar hoeken en randen, en bij elke meting staat de waarde
er direct naast.

![Een afstand, een hoek en een gat meten op een pomphuis](assets/inside/measure.nl.png)

Draai een model door een snede die altijd naar je toe gericht is, snijd het van boven af, of gebruik
beide sneden tegelijk om er een hoek uit te snijden. Wat de snede wegneemt blijft zichtbaar als een
doorzichtige schim. Maak het doorzichtig, geef elk object een eigen kleur en zie de maat van elk object.

<video class="pv-video" src="../assets/inside/clip-facing.mp4" poster="../assets/inside/clip-facing.jpg"
       autoplay loop muted playsinline preload="metadata" aria-label="Een pomphuis draait door een rechtopstaande snede en laat zijn binnenkant zien"></video>

[Bekijk hoe het werkt](inspect.md){ .md-button .md-button--primary }

## Mogelijkheden

| | |
|---|---|
| **STL** | Een vloeiend belicht model op een printplaat, met afmetingen, aantal driehoeken en volume. |
| **3MF** | Elk object op de plaat, ook projecten uit Creality Print, OrcaSlicer en Bambu Studio. Toon of verberg elk object (met de maat erbij), bekijk de printer- en filamentinstellingen van het project en de miniatuur. Een project met meerdere platen toont ze allemaal naast elkaar, of één tegelijk ([details](use.md#3mf-projects-with-several-plates)). Is het project al geslicet, dan zie je de printpaden zonder opnieuw te slicen. **STL exporteren**: bewaar de objecten als gewone STL-bestanden, samen of één per object. |
| **G-code** | Printpaden gekleurd per soort (wanden, vulling, boven/onder, support, bruggen, verplaatsingen…), een laagschuif, "Alleen deze laag tonen", printtijd, filamentverbruik en de voorbeeldafbeelding van de slicer. Ook de binaire G-code van Prusa (`.bgcode`) en geslicete bestanden uit Bambu Studio en OrcaSlicer (`.gcode.3mf`). |
| **In je model kijken** | **Weergave** → draadmodel, röntgen, van boven afsnijden en een snede die meedraait met de weergave, elk apart of beide tegelijk, met het weggesneden deel als doorzichtige schim; plus de maat van elk object en **Meten** voor afstanden, hoeken en cirkels, van gat tot gat en tussen twee vlakken. [Details](inspect.md). |
| **Controleren voor het printen** | **Controleren** → overhangen, dunne wanden, gaten, verwarde (non-manifold) randen, binnenstebuiten gekeerde vlakken en losse delen, gekleurd op het model, met een aantal per controle. [Details](inspect.md#check-before-printing). |
| **FreeCAD** | Open `.FCStd`-documenten om ze te bekijken: in 3D, precies zoals FreeCAD ze toont (alleen zichtbare bodies), met één klik om ze in FreeCAD te openen of als STL naar je slicer te sturen. Gebruikt je geïnstalleerde FreeCAD; zonder FreeCAD zie je nog steeds de voorbeeldafbeelding. [Meer](cad.md#freecad-files). |
| **STEP** | Open CAD-bestanden `.step` / `.stp`: in 3D met hulp van je geïnstalleerde FreeCAD (op de achtergrond omgezet en daarna onthouden), met het CAD-programma, de auteur en de datum uit het bestand. OrcaSlicer, PrusaSlicer en Bambu Studio krijgen het STEP-bestand zelf; andere slicers een STL. [Meer](cad.md#step-files). |
| **OBJ, PLY, OFF, glTF / GLB** | Andere gangbare 3D-formaten, met de kleuren uit het bestand (texturen worden niet getoond). Objecten in OBJ en scènes in glTF worden als losse objecten getoond. OBJ gaat zoals het is naar je slicer; PLY, OFF en glTF worden als STL verstuurd, omdat niet elke slicer ze leest. [Meer](cad.md#other-3d-formats). |
| **ZIP-bestanden** | Open een gedownload modelpakket (Printables, Thingiverse, …) direct. Alleen de 3D-bestanden worden gebruikt; afbeeldingen, documenten en links worden overgeslagen. Kies een model uit de lijst, of **toon alles** naast elkaar; stuur één model of alle modellen naar je slicer. [Meer](use.md#zip-files). |
| **Openen in je slicer** | Eén klik (of `Ctrl+P`) opent het huidige bestand in je slicer. Geïnstalleerde slicers worden automatisch gevonden. |
| **Standaard-app** | Optioneel: laat PrintView3D `.stl`-, `.3mf`- en `.gcode`-bestanden openen als je erop dubbelklikt. Volledig terug te draaien. |
| **Jouw taal** | English, العربية (Arabisch, van rechts naar links), Nederlands, Deutsch, Français, Español, Română en 简体中文; altijd te wisselen in Instellingen, zonder herstart. [Help vertalen](contribute.md#translations). |
| **Thema's** | Vier stijlen — Standaard, Grijs, Grafiet (warm, rustig voor de ogen) en Ember (oranje en teal) — elk licht of donker, of volgend op je systeem, voor het venster en de 3D-weergave. Wissel met het palet-icoon, `Ctrl+T` (volgende stijl) of `Ctrl+Shift+T` (licht ↔ donker). De kleuren van de printpaden blijven in elk thema hetzelfde. |
| **Miniaturen** | Windows Verkenner toont voorbeelden van 3MF-, STL-, G-code- en FreeCAD-bestanden (geïnstalleerd met PrintView3D, optioneel). Op macOS (bèta) toont de Finder miniaturen van 3MF-, STL-, G-code-, FreeCAD-, OBJ- en PLY-bestanden, en **Quick Look** (spatiebalk) toont STL-, 3MF-, OBJ- en PLY-modellen in 3D. [Details](install.md#quick-look). |
| **Updates** | **Controleren op updates** in Instellingen, of één keer per dag als je dat toestaat. Op Windows downloadt, controleert en installeert één klik de nieuwe versie. De versie in de hoek krijgt een rode stip als er een update klaarstaat. [Wat er verstuurd wordt](use.md#updates-and-privacy). |
| **Eén venster** | Een bestand waarop je dubbelklikt terwijl PrintView3D open is, verschijnt in dat venster in plaats van in een nieuw venster. Liever een venster per bestand? **Instellingen → Bestanden → Elk bestand in een nieuw venster openen**. |
| **Startpagina** | Je recente bestanden, met een voorbeeldkaartje van het bestand onder de muis: de afbeelding in een 3MF-, G-code- (ook van Creality Print) of FreeCAD-bestand, of de foto van de maker in een ZIP, met de naam en de map. Kan uit. [Details](use.md). |
| **Je eigen werkbalk** | Verberg de knoppen die je niet gebruikt, maak de weergaveknoppen korter tot een naam, een toets of een pictogram, en voeg ze samen tot één groep (**Instellingen → Werkbalk**). Verborgen knoppen houden hun toets en blijven in het **☰**-menu. [Details](use.md#toolbar-buttons). |
| **Prettig in gebruik** | Camera zoals in een slicer, slepen en neerzetten, recente bestanden, een hele map openen, schermafbeeldingen, millimeter of inch, en sneltoetsen die je zelf kunt kiezen. |

<table>
<tr>
<td width="50%"><img src="../screenshot-3mf.png" alt="Een 3MF-plaat met vier objecten"><br><sub>3MF-project: elk object in de lijst, elk kan verborgen worden.</sub></td>
<td width="50%"><img src="../screenshot-layer.png" alt="Eén G-code-laag van boven gezien"><br><sub>"Alleen deze laag tonen": wanden en vulling van één laag.</sub></td>
</tr>
<tr>
<td width="50%"><img src="../screenshot-model.png" alt="Een STL-model op de printplaat"><br><sub>STL-model met afmetingen en volume.</sub></td>
<td width="50%"><img src="../screenshot-slicer-menu.png" alt="De slicerknop met zijn menu"><br><sub>Het pijltje ▾ stuurt het bestand één keer naar een andere slicer.</sub></td>
</tr>
</table>

## Ondersteunde slicers

Worden automatisch gevonden als ze geïnstalleerd zijn:

**Creality Print · OrcaSlicer · Bambu Studio · PrusaSlicer · UltiMaker Cura · Elegoo Slicer · Anycubic Slicer Next**

Elke andere slicer werkt ook: kies hem als **Ander programma** in Instellingen.
