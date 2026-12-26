# Cover icons

The icons on the printed cover: church, parsonage, website, e-mail and telephone. They were supplied by the
parish's administrator with the cover design, and each includes its own translucent rounded badge. The cover
draws them inline as vectors, at the badge sizes in `LAYOUT` (`app/render/cover.py`).

To change the cover's icons, replace these files and keep their names. Each must be a plain SVG drawing:
the application refuses SVGs with scripts, event handlers or external references.
