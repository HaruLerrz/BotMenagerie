# Resolved Python dependency licenses

Dependency baseline source: `4fd7a54b907253f50485c6900f8b4a74d8f6aa19`. Python 3.12.10 / Windows.

Counts exclude BotMenagerie. Profiles overlap and are not additive. All 47 Python distributions below include BotMenagerie; main SBOM also identifies 2 runtime-probed embedded libraries.

| Profile | Recursive dependencies |
| --- | ---: |
| runtime | 22 |
| runtime-all | 34 |
| test | 29 |
| build | 6 |
| installer | 1 |

| Distribution | Version | License expression | Profiles |
| --- | --- | --- | --- |
| aiohappyeyeballs | 2.7.1 | PSF-2.0 | runtime, runtime-all, test |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT | runtime, runtime-all, test |
| aiosignal | 1.4.0 | Apache-2.0 | runtime, runtime-all, test |
| anyio | 4.16.0 | MIT | runtime, runtime-all, test |
| attrs | 26.1.0 | MIT | runtime, runtime-all, test |
| botmenagerie | 0.2.0.dev12 | MIT | runtime, runtime-all, test |
| boto3 | 1.45.2 | Apache-2.0 | runtime-all |
| botocore | 1.45.2 | Apache-2.0 | runtime-all |
| build | 1.6.1 | MIT | build |
| certifi | 2026.11.20 | MPL-2.0 | runtime, runtime-all, test |
| cffi | 2.1.1 | MIT-0 AND MIT | runtime-all |
| colorama | 0.4.6 | BSD-3-Clause | test, build |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | runtime-all |
| defusedxml | 0.7.1 | PSF-2.0 | runtime, runtime-all, test |
| discord.py | 2.7.1 | MIT AND BSD-3-Clause | runtime, runtime-all, test |
| et_xmlfile | 2.0.0 | MIT AND Python-2.0 | runtime, runtime-all, test |
| frozenlist | 1.8.0 | Apache-2.0 | runtime, runtime-all, test |
| google-auth | 2.63.7 | Apache-2.0 | runtime-all |
| h11 | 0.16.0 | MIT | runtime, runtime-all, test |
| httpcore | 1.0.9 | BSD-3-Clause | runtime, runtime-all, test |
| httpx | 0.29.0 | BSD-3-Clause | runtime, runtime-all, test |
| idna | 3.22 | BSD-3-Clause | runtime, runtime-all, test |
| iniconfig | 2.3.1 | MIT | test |
| jmespath | 1.1.0 | MIT | runtime-all |
| multidict | 7.3.0 | Apache-2.0 | runtime, runtime-all, test |
| opencc-python-reimplemented | 0.1.7 | Apache-2.0 | runtime, runtime-all, test |
| openpyxl | 3.1.5 | MIT | runtime, runtime-all, test |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | test, build |
| pip | 25.0.1 | MIT | installer |
| pluggy | 1.7.0 | MIT | test |
| propcache | 0.5.4 | Apache-2.0 | runtime, runtime-all, test |
| pyasn1 | 0.6.5 | BSD-2-Clause | runtime-all |
| pyasn1_modules | 0.4.2 | BSD-2-Clause | runtime-all |
| pycparser | 3.12 | BSD-3-Clause | runtime-all |
| Pygments | 2.21.0 | BSD-2-Clause | test |
| pyproject_hooks | 1.3.3 | MIT | build |
| pytest | 9.2.0 | MIT | test |
| pytest-asyncio | 1.5.0 | Apache-2.0 | test |
| python-dateutil | 4.0.0 | BSD-3-Clause | runtime-all |
| python-dotenv | 1.2.4 | BSD-3-Clause | runtime, runtime-all, test |
| s3transfer | 0.19.4 | Apache-2.0 | runtime-all |
| setuptools | 84.2.1 | MIT | build |
| typing_extensions | 4.16.0 | PSF-2.0 | runtime, runtime-all, test |
| tzdata | 2026.6 | Apache-2.0 | runtime, runtime-all, test |
| urllib3 | 2.8.1 | MIT | runtime-all |
| wheel | 0.48.0 | MIT | build |
| yarl | 1.25.1 | Apache-2.0 | runtime, runtime-all, test |

`cffi` combines its distribution MIT-0 terms with MIT-licensed libffi headers in the exact-version Windows source; see native supplement. `discord.py` includes BSD-3-Clause libopus DLLs. `et_xmlfile` retains Python historical terms.

Known embedded libraries and native DLL/PYD hashes: `native-components.json`. Exact-upstream cryptography Cargo.lock has 33 external crates, archive SHA-256 checked; this conservative source/build graph is in `cryptography-source-lock.json`, separate from the installed Python graph. Exact linked Rust features, complete compiler runtime, OS and container SBOM are not claimed.
