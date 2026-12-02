# Credits and acknowledgments

This project stands on earlier public work on Yaesu firmware. Every page and tool here that uses an idea from one of these projects says so, and the browser patcher page ([project #13](https://github.com/Reid-n0rc/FT-710_Custom_Firmware/issues/13)) carries these acknowledgments in its footer.

| Project | Author | Licence | What we take from it |
|---|---|---|---|
| [ft891-internals](https://github.com/fventuri/ft891-internals) and [891flash](https://github.com/fventuri/891flash) | fventuri | 891flash is **MIT** | The original idea of decoding Yaesu's `.SFL` update files and **patching firmware in the browser**, and the SFL cipher approach that every later tool builds on. |
| [ft710-internals](https://github.com/Nikolay-Kha/ft710-internals) | Nikolay-Kha | **Unlicense** (public domain) | Brought the SFL decode/encode tool to the FT-710 and documented the four images. An independent second source for the file format. |
| [Yaesu-FTX-1-mod](https://github.com/sq9pd/Yaesu-FTX-1-mod) (page: ftx-1-mod.sq9pd.pl) | sq9pd | **no licence file** | The model for our browser patcher page: upload your own stock file, patch in the browser, download the result. **Credited as inspiration only — its code is not copied**, because it carries no licence. Our page is reimplemented from this project's own upstream Python tools. |
| [ftx1_rev](https://github.com/SernRounder/ftx1_rev) | SernRounder | **GPL-3.0** | The method for adding real features to a sister radio (FTX-1): compile new code, place it in free firmware space, hook the stock code, and gate everything behind offline emulation. We take the **techniques**; any file copied or adapted from it carries GPL-3.0 and is listed per the upstream rule. |

The stock-firmware facts these projects and this repository rely on are documented and cited in upstream [FT-710_Firmware](https://github.com/Reid-n0rc/FT-710_Firmware). The Yaesu firmware itself is copyrighted by Yaesu and is never hosted or redistributed here or on the page; the page only patches a file the user already has.
