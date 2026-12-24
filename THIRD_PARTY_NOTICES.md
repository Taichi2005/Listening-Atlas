# Third-party notices — Listening Atlas 2.4 (Windows x64 distribution)

These notices cover the CPython runtime and its standard-library / native dependencies in the Windows distribution. They do not change or assign a license to Listening Atlas's own code. Third-party notices and the original Python license remain with the distribution.

## CPython 3.13.17 and Windows binaries

- Python Software Foundation — CPython 3.13.17. Original installed distribution license: `third-party-notices/CPython-3.13.17-LICENSE.txt` (also preserved as `runtime/LICENSE.txt` in the binary distribution).
- The official CPython 3.13.17 documentation's history, license, and included-software notices are preserved in `third-party-notices/CPython-3.13.17-Doc-license.rst`. Source: https://github.com/python/cpython/blob/v3.13.17/Doc/license.rst .
- The official Windows build dependency manifest, used to verify versions, is https://github.com/python/cpython/blob/v3.13.17/PCbuild/get_externals.bat . The runtime reports Python 3.13.17, OpenSSL 3.5.9, zlib 1.3.1, SQLite 3.50.4, Expat 2.8.5, and mpdecimal 4.0.0.
- Repackaging summary: the installed CPython executable, Python DLLs, selected standard binary extensions and associated DLLs were copied without modifying their binary content. A selected standard-library source subset was put into `python313.zip`; the import path was configured with `python313._pth` for app-local use. No third-party Python package, personal file, test history, or private input is included. The GitHub distribution omits separately distributed Microsoft Visual C++ runtime DLLs. It includes no modifications to upstream CPython source code.
- The original CPython Windows binary license includes *Additional Conditions for this Windows binary build*, including conditions regarding Microsoft Distributable Code embedded in binaries. Those conditions are preserved and apply to the Windows CPython components; use and further distribution of those components is subject to those conditions. No separate Visual C++ runtime DLL is distributed in this GitHub package. If the required x64 Visual C++ runtime is not already installed, obtain it directly from Microsoft: https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist . Install the supported x64 version compatible with MSVC 14.51.36247.0 or newer; comply with Microsoft's installer terms. See also https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files .

## External components in the CPython runtime

| Component | Version | Official notice included | Upstream source |
| --- | --- | --- | --- |
| OpenSSL (`libcrypto-3.dll`, `libssl-3.dll`, Python SSL/hash extensions) | 3.5.9 | Apache 2.0, `OpenSSL-3.5.9-LICENSE.txt`; upstream acknowledgements | https://github.com/openssl/openssl/tree/openssl-3.5.9 |
| zlib (`zlib1.dll`, compression extension) | 1.3.1 | zlib license, `zlib-1.3.1-LICENSE.txt` | https://github.com/madler/zlib/tree/v1.3.1 |
| SQLite (`sqlite3.dll`, `_sqlite3.pyd`) | 3.50.4 | SQLite public domain; see `SQLite-3.50.4-PUBLIC-DOMAIN.txt` | https://www.sqlite.org/copyright.html |
| Expat (`pyexpat.pyd` and associated XML bindings) | 2.8.5 | MIT notice, `Expat-2.8.5-COPYING.txt` | https://github.com/python/cpython/blob/v3.13.17/Modules/expat/COPYING |
| mpdecimal (`_decimal.pyd`) | 4.0.0 | BSD notice, `mpdecimal-4.0.0-COPYRIGHT.txt` | https://github.com/python/cpython-source-deps/tree/mpdecimal-4.0.0 |
| libffi (`libffi-8.dll`, `_ctypes.pyd`) | 3.4.4 | MIT notice, `libffi-3.4.4-LICENSE.txt` | https://github.com/libffi/libffi/tree/v3.4.4 |
| bzip2 (`_bz2.pyd`) | 1.0.8 | `bzip2-1.0.8-LICENSE.txt` | https://github.com/python/cpython-source-deps/tree/bzip2-1.0.8 |
| XZ Utils/liblzma (`_lzma.pyd`) | 5.2.5 | `XZ-5.2.5-COPYING.txt` (the supplied liblzma component is public domain; this package does not distribute the XZ command-line tools) | https://github.com/python/cpython-source-deps/tree/xz-5.2.5 |

Notice filenames in this table are in `third-party-notices/`. The official upstream license files are included unmodified; standard-library source-file license headers are retained as packaged. The CPython documentation license also contains additional notices for included modules and data. Nothing in these notices claims authorship of the external components or changes their license terms.

The application requires the system .NET Framework and uses Microsoft Edge for its separate browser window; these are not bundled or redistributed.

