# APKM GitHub Pages

[Migrate an existing repository](../docs/MIGRATION.md)

The static page lives in `site/index.html` and `site/assets/`. It uses Material 3 styling in CSS and Kotlin/JS for platform selection, language, theme, navigation and clipboard controls. Without JavaScript the page shows all installation guides.

To rebuild after editing `web/Portal.kt`, use a JDK and Kotlin 2.2.21 with the JS standard library. From the repository root:

```sh
KOTLIN_HOME=/path/to/kotlinc sh web/build.sh
python3 -m http.server 8000 --directory site
```

Alternatively, set `KOTLIN_LIB` to the directory containing the compiler jars and `kotlin-stdlib-js*.klib`. Preview at http://localhost:8000/ and commit the generated `site/assets/portal.js` with its source. GitHub Pages publishes `site/` directly.
