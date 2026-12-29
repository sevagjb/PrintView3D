# Noutăți

## 0.36.0
Mai multe modele se deschid așa cum trebuie. Cele mai multe corecturi vin de la oameni care folosesc PrintView3D.
- **Fișiere feliate cu mai multe plăci** (`.gcode.3mf`): imaginea, timpul de printare, filamentul și dimensiunea
  plăcii se schimbă acum când alegi altă placă. Înainte dispăreau.
- **Modelele arată așa cum trebuie:**
  - glTF și GLB: culorile foarte închise rămân închise. Înainte apăreau aproape albe.
  - PLY: fișierele în care muchiile sau coordonatele de textură sunt scrise înaintea vârfurilor unei fețe au
    forma corectă.
  - OBJ: fișierele cu note după puncte sau fețe (`# front face`) se deschid.
- **G-code scris fără spații** (`G1X10E2`) este desenat la locul potrivit, iar numerele foarte mici, precum
  `1E-05`, sunt citite corect.
- **Deschiderea unui dosar:** dacă un fișier nu poate fi deschis, lista rămâne cea a dosarului pe care îl vezi,
  iar fișierul de pe ecran rămâne selectat.
- **macOS:** poți alege orice aplicație (`.app`) ca **Program personalizat…** pentru slicer. Înainte,
  PrintView3D spunea că fișierul nu există.
- **Un fișier de setări deteriorat**, cu un număr imposibil de mare, nu mai împiedică pornirea PrintView3D.
- **Mulțumiri lui @pankuprudhviraju1** pentru aproape toate aceste corecturi și lui **@kvikitareddy-git** pentru
  cea despre slicerele de pe macOS.

## 0.27.0
- **Ambele tăieri deodată** ([#70](https://github.com/sevagjb/PrintView3D/issues/70)): **Tăiere de sus** (`C`) și **Tăiere din față** (`V`)
  pot fi pornite împreună, ca să tai un colț din model. Fiecare tastă pornește și oprește tăierea ei, iar
  panoul lateral are câte un glisor pentru fiecare, **Înălțime** și **Adâncime**. Partea tăiată rămâne o
  singură fantomă uniformă, fără să se întunece acolo unde tăierile se suprapun, iar fiecare plan de tăiere
  se oprește unde începe cealaltă tăiere. **Oprește** și **Resetează vizualizarea** le opresc pe amândouă.
- **Mulțumiri lui [@covrig](https://github.com/covrig)** pentru idee și pentru cererea unei fantome uniforme.
