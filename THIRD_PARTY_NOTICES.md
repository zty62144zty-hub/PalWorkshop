# Third-party notices

PalWorkshop is an independent project. Palworld names and marks belong to their respective owners. The lookup tables contain identifiers, labels and paths for interoperability with a local installation. No game textures, executable files, save files or game archives are bundled. The pastel pixel theme is included with the project.

- [Python 3.12.10](https://www.python.org/downloads/release/python-31210/) Windows embeddable distribution. See `runtime/LICENSE.txt` in each binary package.
- [pyooz 0.0.8](https://pypi.org/project/pyooz/0.0.8/) is distributed under GPL-3.0-or-later. The original source distribution including dependency code is included in `sources/`. See the license and notices in those sources.
- The Windows pyooz binary loads MSVCP140.dll from the [Microsoft Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). Microsoft provides the [official x64 installer](https://aka.ms/vc14/vc_redist.x64.exe) separately. PalWorkshop does not install it automatically.
- [Microsoft.Web.WebView2 SDK 1.0.3537.50](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3537.50) redistributable components. The SDK license and notices are included in the package's `licenses/` directory. The installed WebView2 Runtime is provided separately by Microsoft.
- The program source and Windows build instructions are included in the `sources/` directory of both distributions. The optional single-player Lua extension is included. UE4SS is not bundled.

The skill, growth, job and breeding lookups cover Steam Build 27199634. The editor uses short localized labels, numeric parameters and condensed effect summaries. Reference material consulted for breeding rules includes [PalMods](https://www.palmods.gg/guides/whats-new/tower-pal-breeding), [Palworld Breeding](https://palworldbreeding.gg/guides/how-breeding-works) and [PalworldCalc](https://palworldcalc.com/pals/astralym/). These services are not contacted by the app.

The new individual and job editors use numeric data from the same installed game build, with [Pal stats](https://palworld.wiki.gg/wiki/Pal_Stats) and [work suitability](https://www.palmods.gg/guides/whats-new/work-suitability) as additional references. Estimates in the inheritance panel are based on community models for [mutation candidates](https://gatgem.com/g/palworld/159), [radiant eggs](https://bloxodes.com/articles/palworld-radiant-mutated-eggs), [species weights](https://palworld.gamevault.in/zh-hans/breeding/), [cake effects and passive inheritance](https://www.palmods.gg/tools/mutation) and [individual values](https://palworld.wiki.gg/wiki/Breeding). Results are not guaranteed.

The project license applies to our original code. Third-party components retain their own licenses and copyright notices.
