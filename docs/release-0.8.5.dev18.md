# BioPack 0.8.5.dev18

The project workbench, original console and preparation page each provide a visible GitHub link to https://github.com/ChenGrogu/BioPack. It opens in a separate tab with `noopener noreferrer` and stays the same in English and Chinese. Existing packaging, method library, data conversion, benchmark preparation, REST/MCP and Docker/SIF functionality is retained.

At the owner's request, local paper-test projects, calls, uploads and attempt directories were removed from the active workbenches after private archival. Every remaining database row was checked unchanged. Failed attempts remain in the local archive; they are excluded from this public update. No method capability or scientific acceptance condition was changed.

## Installation

Use Python 3.11. Install the wheel with `[web,agent]` extras, or follow the repository README. On this operator machine, `E:/BioPack-clean/Start-BioPack.cmd` opens the separate empty workbench on port 8808. Existing services retain their other projects. Model access and a Linux container runtime are separate prerequisites.

## Validation and limits

The prior dev17 implementation passed 1,063 tests, skipped 2, and independently verified 781 installed package files. This release changes repository links, UI markup/style and publication documentation; current targeted checks and real UI observations are recorded in `results/github-release-20261202/acceptance.json`. Prior dev15 Docker/SingularityCE-helper file-transport checks remain separate engineering evidence. No new biological analysis, image-build success rate, Apptainer or Slurm execution is claimed.

Source, wheel and launcher artifacts exclude credentials, connection tokens, private databases, uploaded papers and virtual environments. Local archived evidence is not part of GitHub. The GPB scientific case records and denominators are unchanged.

Current checks: 54 targeted tests passed in 36.88 seconds; 781 installed wheel files matched. Real English and Chinese workbench screenshots confirm the link is visible and the test project is absent. Actual external-link navigation was not verified because the Windows computer-use URL guard stopped interaction. Screenshots containing the operator browser chrome are kept locally. All three served page URLs and external-link attributes were checked.

The actual staged publication tree was independently checked: **1,063 tests passed, 2 skipped, 12 warnings**, in **178.73 seconds**. This verifies the published file selection, including its test dependencies, rather than relying only on the larger development checkout. See `published-tree-pytest.log`.
