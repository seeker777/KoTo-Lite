# KoTo Lite

**Kototoro, but only for manhwa and manga — with Arabic translation built in.**

KoTo Lite is a lightweight Android fork of [Kototoro](https://github.com/Kototoro-app/Kototoro).
Video, novels and everything that only served them are removed, so what is left
is a fast, clean manhwa/manga reader with a translation engine made for reading
English and Korean chapters in Arabic.

Current version: **2.6.12** (matching upstream Kototoro 2.6.12)

## Download

Get the latest APK from [Releases](https://github.com/seeker7jp-kototoro/KoTo-Lite/releases).
New versions install over the old one and keep your library and settings.

## What is different from Kototoro

- **Manhwa and manga only** — the video player, the novel reader and their
  settings are gone, along with the unused surfaces around them.
- **Arabic translation (فصحى)** — translate a page while reading, or a whole
  chapter at once. The source language can be **English or Korean**.
- **One CBZ per translated chapter**, in a folder per title, like chapter
  downloads — no loose per-page files.
- **Translated chapters work offline** — a downloaded, translated chapter
  opens with its Arabic translation and no network.
- **Translated bubbles take the original bubble colour**, with readable text
  on dark and coloured bubbles.
- Names are preserved and transliterated consistently, garbled OCR lettering
  is repaired before translation, and ordinary words are translated, never
  sounded out.
- **Fast details and chapter lists**, a distinct delete-translation icon, and
  chapters whose files were deleted outside the app load fresh from their
  source again.
- Translation settings in Kototoro-style cards, burgundy KoTo Lite icon
  everywhere including notifications, and a clean interface with no clutter.
- All extension and repository types are kept: Mihon, Legado, TVBox,
  LNReader, Aniyomi and the rest.

Whole-chapter translation uses the free engine; Gemini stays available for
reader pages if you configure a key and choose it.

## Building

The app is reconstructed from an upstream Kototoro tag by `manga_build.sh`:
it applies the KoTo Lite patch, merges the manga-only fork, then applies the
numbered fix scripts in this repository in order. The
**KoTo Lite Manga-only** GitHub Actions workflow runs the whole chain and,
with publish on, creates the release.

## Disclaimer

KoTo Lite does not host or bundle any content. All content comes from
user-installed, third-party extensions and sources. The developer is not
affiliated with any content provider and takes no responsibility for content
accessed through user-configured endpoints.

## License and credits

Apache License 2.0, like upstream. KoTo Lite is based on
[Kototoro](https://github.com/Kototoro-app/Kototoro) and the manga-only fork
[Asd12-h/Kotoro-manga-only](https://github.com/Asd12-h/Kotoro-manga-only);
all credit for the reader itself goes to those projects.
