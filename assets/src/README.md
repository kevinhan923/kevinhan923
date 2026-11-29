# Source of the profile header

`hero-light.html` and `hero-dark.html` are the pages the two header images are rendered from. Each one is self-contained: the dotted map is inline SVG, and the text uses macOS system typefaces (Helvetica Neue, Avenir Next).

To change the header, edit both HTML files, then render each one to `assets/hero-light.png` and `assets/hero-dark.png` at 800 x 370 CSS pixels, 2x scale:

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --hide-scrollbars \
  --force-device-scale-factor=2 --default-background-color=00000000 \
  --window-size=800,370 --screenshot=assets/hero-light.png "file://$PWD/assets/src/hero-light.html"
```

Run the same command with `hero-dark` for the dark-mode image.

The land outline comes from Natural Earth (public domain), through the `world-atlas` package.
