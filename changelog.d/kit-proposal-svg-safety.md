### Security
- A proposal's SVG is checked against an allowlist before it is used
  (portrayal-site#286). Every skin box (any `.svg` the set brings) keeps only
  the static shape, text, gradient and clip elements and their presentation
  attributes that library skins use; `script`, `foreignObject`, `image`, `a`,
  `style`, `set`/`animate`, `on*` handlers, an `href` that is not `#id`, a
  `url()` that leaves the skin, `javascript:` and `expression(` are each an
  `unsafe-svg` error on the skin's box at their line, and are stripped before
  the file is written, so they never reach `renderProposal`'s faces or dist. A
  DOCTYPE, an entity or a processing instruction refuses the whole skin (the
  part is drawn as a skinless one). A clean skin is used byte for byte.
  `renderProposal` also refuses to hand back a drawing whose SVG could run or
  load anything, whatever of the proposal put it there.
- The kit reads face SVG into the page with `DOMParser` as XML and removes
  what could run or load before importing it (`@portrayal/kit/svg-inert`), in
  the 3D viewer's hit index, relief extraction and restyle, lamp phases and
  zone layout, in place of `innerHTML`. Library faces carry none of what is
  removed and read as before.
