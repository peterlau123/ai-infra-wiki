---
tags: [type/source-analysis, entity/7-zip, domain/compression]
---

# 7-Zip Source Code Context

## Project Structure (Top-Level)

```
D:\workspace\7zip\
├── Asm/          — Assembly-optimized routines (x86, arm, arm64)
├── C/            — Pure C reference implementations (LZMA SDK core)
├── CPP/          — C++ wrapper: 7zip engine, archive handlers, UI
└── DOC/          — Documentation (formats, license, changelog)
```

---

## 1. CPP/7zip/Compress/ — Codec Implementations

### Compression Codecs (registered via REGISTER_CODEC_E / REGISTER_CODEC_2 macros)

| Codec | ID (hex) | File Pair | Encoder? | Notes |
|---|---|---|---|---|
| Copy | 0x00 | `CopyCoder.*` | Yes | Raw passthrough |
| **LZMA** | 0x30101 | `LzmaDecoder.*` / `LzmaEncoder.*` | Conditional | Primary 7z method (Markov-chain LZ) |
| **LZMA2** | 0x21 | `Lzma2Decoder.*` / `Lzma2Encoder.*` | Conditional | Multithreaded LZMA variant |
| **BZip2** | 0x40202 | `BZip2Decoder.*` / `BZip2Encoder.*` | Conditional | Block-sorting compressor |
| **Deflate** | 0x40108 | `DeflateDecoder.*` / `DeflateEncoder.*` | Conditional | Standard ZIP deflate |
| **Deflate64** | 0x40109 | `DeflateDecoder.*` (`CCOMCoder64`) | Conditional | Enhanced deflate |
| **PPMd** | 0x30401 | `PpmdDecoder.*` / `PpmdEncoder.*` | Conditional | Prediction by Partial Match |
| **Zstd** | ? | `ZstdDecoder.*` | Decode only | Zstandard (newer addition) |
| **Lzfse** | ? | `LzfseDecoder.*` | Decode only | Apple LZFSE |
| **Lzms** | ? | `LzmsDecoder.*` | Decode only | Microsoft LZMS |
| **Zlib** | ? | `ZlibDecoder.*` / `ZlibEncoder.*` | Conditional | RFC 1950 wrapper |
| **Xz** | — | `XzDecoder.*` / `XzEncoder.*` | Conditional | XZ container format |
| **Lzx** | — | `LzxDecoder.*` | Decode only | LZX (cabinet) |
| **Lzh** | — | `LzhDecoder.*` | Decode only | LHA/LZH |
| **Z** | 5 | `ZDecoder.*` | Decode only | Unix compress (.Z) |
| Rar1 | 0x40301 | `Rar1Decoder.*` | Decode only | RAR v1.5 |
| Rar2 | 0x40302 | `Rar2Decoder.*` | Decode only | RAR v2.x |
| Rar3 | 0x40303 | `Rar3Decoder.*` (+ `Rar3Vm.*`) | Decode only | RAR v3 (includes RAR VM) |
| Rar5 | 0x40305 | `Rar5Decoder.*` | Decode only | RAR v5 |
| Implode | — | `ImplodeDecoder.*` | Decode only | PKWare implode (old ZIP) |
| Shrink | — | `ShrinkDecoder.*` | Decode only | PKWare shrink |
| Quantum | — | `QuantumDecoder.*` | Decode only | Quantum (.cab) |
| Xpress | — | `XpressDecoder.*` | Decode only | LZXpress (WIM, CAB) |
| Bitl | — | `BitlDecoder.*` | Decode only | BitLocker |

### Filters (registered via REGISTER_FILTER_E / REGISTER_FILTER)

| Filter | ID (hex) | File | Notes |
|---|---|---|---|
| **BCJ** | 0x3030103 | `BcjCoder.*` | x86 branch/call converter |
| **BCJ2** | 0x303011B | `Bcj2Coder.*` (ICompressCoder2, 4 streams) | x86 branch w/ 2nd stream |
| **Delta** | — | `DeltaFilter.cpp` | Delta filter (raw bytes/words) |
| **ByteSwap** | — | `ByteSwap.cpp` | Endianness swap |
| **ARM** | 0x3030501 | `BranchMisc.*` | ARM branch converter |
| **ARM64** | 0xa | `BranchMisc.*` | ARM64 branch converter |
| **ARMT** | 0x3030701 | `BranchMisc.*` | ARM Thumb branch converter |
| **PPC** | 0x3030205 | `BranchMisc.*` | PowerPC branch converter |
| **IA64** | 0x3030401 | `BranchMisc.*` | Itanium branch converter |
| **SPARC** | 0x3030805 | `BranchMisc.*` | SPARC branch converter |
| **RISCV** | 0xb | `BranchMisc.*` | RISC-V branch converter |

### Registration Mechanism
Each codec has a `*Register.cpp` file that uses macros from `Common/RegisterCodec.h`:
- `REGISTER_CODEC_E` — extract-only or full (depends on `Z7_EXTRACT_ONLY` define)
- `REGISTER_CODEC_2` — explicit decoder + encoder (always both)
- `REGISTER_CODECS_VAR` + `REGISTER_CODECS` — batch register for codec families
- `REGISTER_FILTER_E` — for filters (implements `ICompressFilter`, not `ICompressCoder`)
- Static global constructor pattern: the registration struct's ctor calls `RegisterCodec()` at startup

Method IDs are `UInt64` (`CMethodId` typedef in `Common/MethodId.h`).

---

## 2. CPP/7zip/Archive/ — Archive Format Handlers

### Archive Formats with Subdirectories

| Directory | Handler Name | Extensions | Read/Write | Key Files |
|---|---|---|---|---|
| `7z/` | 7z | .7z | R+W | `7zHandler.*`, `7zIn.*`, `7zOut.*`, `7zDecode.*`, `7zEncode.*`, `7zUpdate.*` |
| `Zip/` | zip | .zip .jar .xpi .apk .docx .xlsx .epub .ipa .appx | R+W | `ZipHandler.*`, `ZipIn.*`, `ZipOut.*`, `ZipUpdate.*`, `ZipAddCommon.*` |
| `Tar/` | tar | .tar .ova | R+W | `TarHandler.*`, `TarIn.*`, `TarOut.*`, `TarUpdate.*` |
| `Rar/` | Rar / Rar5 | .rar .r00 | Read only | `RarHandler.*`, `Rar5Handler.*` |
| `Cab/` | Cab | .cab | Read only | `CabHandler.*`, `CabIn.*`, `CabHeader.*` |
| `Chm/` | Chm / Hxs | .chm .hxs .lit | Read only | `ChmHandler.*`, `ChmIn.*` |
| `Iso/` | Iso | .iso .img | Read only | `IsoHandler.*`, `IsoIn.*`, `IsoHeader.*` |
| `Nsis/` | Nsis | .nsis | Read only | `NsisHandler.*`, `NsisIn.*`, `NsisDecode.*` |
| `Wim/` | wim | .wim .swm .esd .ppkg | R+W | `WimHandler.*`, `WimIn.*`, `WimHandlerOut.*` |
| `Udf/` | Udf | .udf .iso .img | Read only | `UdfHandler.*`, `UdfIn.*` |

### Single-File Archive Handlers (standalone .cpp files)

| File | Handler | Ext | Read/Write |
|---|---|---|---|
| `Bz2Handler.cpp` | bzip2 | .bz2 .tbz2 | R+W |
| `GzHandler.cpp` | gzip | .gz .tgz | R+W |
| `XzHandler.cpp` | xz | .xz .txz | R+W |
| `ZstdHandler.cpp` | zstd / zstd2 | .zst .tzst | R+W (conditional) |
| `LzmaHandler.cpp` | lzma / lzma86 | .lzma | Read only |
| `PpmdHandler.cpp` | Ppmd | .pmd | Read only |
| `ZHandler.cpp` | Z | .z .taz | Read only |
| `ArjHandler.cpp` | Arj | .arj | Read only |
| `LzhHandler.cpp` | Lzh | .lzh .lha | Read only |
| `RpmHandler.cpp` | Rpm | .rpm | Read only |
| `CpioHandler.cpp` | Cpio | .cpio | Read only |
| `ArHandler.cpp` | Ar | .ar .deb .lib | Read only |
| `PeHandler.cpp` | PE / COFF / TE | .exe .dll .sys .obj | Read only |
| `ElfHandler.cpp` | ELF | .elf | Read only |
| `MachoHandler.cpp` | MachO | .macho | Read only |
| `SwfHandler.cpp` | SWF / SWFc | .swf | Read only |
| `FlvHandler.cpp` | FLV | .flv | Read only |
| `DmgHandler.cpp` | Dmg | .dmg | Read only |
| `HfsHandler.cpp` | HFS | .hfs .hfsx | Read only |
| `NtfsHandler.cpp` | NTFS | .ntfs .img | Read only |
| `FatHandler.cpp` | FAT | .fat .img | Read only |
| `ExtHandler.cpp` | Ext | .ext .ext2/3/4 .img | Read only |
| `SquashfsHandler.cpp` | SquashFS | .squashfs | Read only |
| `CramfsHandler.cpp` | CramFS | .cramfs | Read only |
| `VdiHandler.cpp` | VDI | .vdi | Read only |
| `VhdHandler.cpp` | VHD | .vhd | Read only |
| `VhdxHandler.cpp` | VHDX | .vhdx .avhdx | Read only |
| `VmdkHandler.cpp` | VMDK | .vmdk | Read only |
| `QcowHandler.cpp` | QCOW | .qcow / qcow2 / qcow2c | Read only |
| `MbrHandler.cpp` | MBR | .mbr | Read only |
| `GptHandler.cpp` | GPT | .gpt .mbr | Read only |
| `ApmHandler.cpp` | APM | .apm | Read only |
| `ApfsHandler.cpp` | APFS | .apfs .img | Read only |
| `ComHandler.cpp` | Compound | .msi .msp .doc .xls .ppt | Read only |
| `MslzHandler.cpp` | MsLZ | .mslz | Read only |
| `MubHandler.cpp` | Mub | .mub | Read only |
| `XarHandler.cpp` | Xar | .xar .pkg .xip | Read only |
| `Base64Handler.cpp` | Base64 | .b64 | Read only |
| `IhexHandler.cpp` | IHex | .ihex | Read only |
| `SparseHandler.cpp` | Sparse | .simg .img | Read only |
| `SplitHandler.cpp` | Split | .001 | Read only |
| `LvmHandler.cpp` | LVM | .lvm | Read only |
| `AvbHandler.cpp` | AVB | .avb .img | Read only |
| `LpHandler.cpp` | LP | .lpimg .img | Read only |
| `ElfHandler.cpp` | ELF | .elf | Read only |
| `UefiHandler.cpp` | UEFIc / UEFIf | .scap .uefif | Read only |

### Archive Common (`Archive/Common/`)
- `CoderMixer2.*` — manages chains of coders for folder decoding
- `HandlerOut.*` — base class for archive handlers with output
- `ParseProperties.*` — generic property parsing for archive handlers
- `InStreamWithCRC.*`, `OutStreamWithCRC.*`, `OutStreamWithSha1.*` — stream wrappers for integrity

---

## 3. CPP/7zip/Common/ — Key Interface & Utility Files

### Registration Infrastructure

| File | Purpose |
|---|---|
| `RegisterCodec.h` | `CCodecInfo` struct, `RegisterCodec()` API, REGISTER_CODEC_* macros |
| `RegisterArc.h` | `CArcInfo` struct, `RegisterArc()` API, REGISTER_ARC_* macros |
| `MethodId.h` | `CMethodId = UInt64` typedef |

### Coder Infrastructure

| File | Purpose |
|---|---|
| `CreateCoder.h` / `CreateCoder.cpp` | `CCreatedCoder`, `CreateCoder_Id()`, `FindMethod_Index()`, `CExternalCodecs` for dynamic plugin loading |
| `FilterCoder.*` | Generic filter-to-coder wrapper |
| `CWrappers.*` | I/O stream wrappers |
| `MethodProps.*` | Property parsing for compression methods |

### Stream Utilities

| File | Purpose |
|---|---|
| `FileStreams.*` | `CInFileStream`, `COutFileStream` |
| `LimitedStreams.*` | Cap read/write to a limited range |
| `StreamBinder.*` | Bind output stream to input stream |
| `StreamObjects.*`, `StreamUtils.*` | `CBufInStream`, `CBufOutStream`, `CopyStream` |
| `InBuffer.*`, `OutBuffer.*` | Buffered I/O |

### Progress

| File | Purpose |
|---|---|
| `ProgressUtils.*` | `CLocalProgress` — local progress reporting |
| `ProgressMt.*` | `CMtProgress` — multithreaded progress |

---

## 4. CPP/7zip/UI/Console/ — Console Application Structure

### Entry Points

| File | Purpose |
|---|---|
| `Main.cpp` | `WinMain` for Windows GUI subsystem console? |
| `MainAr.cpp` | `main()` — sets up `g_StdStream`/`g_ErrStream`, ISA check, NT check, Ctrl+C handler, calls `Main2()` |
| `Main2()` | Defined in `UI/Common/ArchiveCommandLine.cpp` |

### UI/Common (shared between Console/GUI/FileManager)

| File | Purpose |
|---|---|
| `ArchiveCommandLine.*` | Parses CLI args, `Main2()` entry point |
| `Extract.*` | Extract engine |
| `Update.*` | Update/compress engine |
| `OpenArchive.*` | Archive open dispatch |
| `LoadCodecs.*` | `CCodecs` class — loads all format/codec/hasher plugins |
| `Bench.*` | Benchmark engine |
| `HashCalc.*` | Hashing/checksum engine |
| `ArchiveExtractCallback.*` | Console extract callback |
| `CompressCall.*` / `CompressCall2.*` | Compression call wrappers |

### Console-Specific Files

| File | Purpose |
|---|---|
| `List.cpp` | `ListArchives()` — archive listing output |
| `BenchCon.cpp` | Console benchmark UI |
| `ExtractCallbackConsole.*` | Console progress callbacks |
| `UpdateCallbackConsole.*` | Console update callbacks |
| `OpenCallbackConsole.*` | Console password/volume prompts |
| `PercentPrinter.*` | `%%` progress print |
| `ConsoleClose.*` | Ctrl+C handler (`CCtrlHandlerSetter`) |
| `UserInputUtils.*` | Console yes/no / password input |

---

## 5. Asm/x86/ — Assembly Optimizations

| File | Purpose |
|---|---|
| `7zAsm.asm` | Common 7z assembler macros |
| `7zCrcOpt.asm` | CRC32 optimized (SSE4.2 CRC32 instruction) |
| `AesOpt.asm` | AES-NI optimized round functions |
| `LzFindOpt.asm` | LZ match finder (SSE2/AVX2) |
| `LzmaDecOpt.asm` | LZMA decoder hot loop (hand-tuned) |
| `Sha1Opt.asm` | SHA-1 (SSE2 / SHANI) |
| `Sha256Opt.asm` | SHA-256 (SSE2 / SHANI / AVX2) |
| `Sort.asm` | Sorting (bitonic sort) |
| `XzCrc64Opt.asm` | CRC64 for XZ (SSE4.2 CRC32C instruction used for CRC64) |

### Asm/arm/ and Asm/arm64/
- `arm/7zCrcOpt.asm` — ARM CRC32 via CRC32 instructions
- `arm64/7zAsm.S`, `arm64/LzmaDecOpt.S` — ARM64 LZMA decoder + macros

---

## 6. Architecture Overview

### Layering
```
┌─────────────────────────────────────────────────────────┐
│  UI Layer: Console (7z.exe) / GUI (7zG.exe) / FM        │
│  ├─ UI/Console/   — CLI entry point (MainAr.cpp → Main2) │
│  ├─ UI/FileManager — Windows Explorer-like shell        │
│  └─ UI/Common/    — Shared: LoadCodecs, Extract, Update │
├─────────────────────────────────────────────────────────┤
│  Engine Layer: CPP/7zip/                                │
│  ├─ Archive/*/  — Format-specific IInArchive/IOutArchive │
│  ├─ Compress/* — ICompressCoder/ICompressFilter codecs  │
│  └─ Common/    — Coder factories, streams, registration │
├─────────────────────────────────────────────────────────┤
│  7z.dll (Plugin Host):                                  │
│  ├─ Archive/ArchiveExports.cpp — DLL exports            │
│  ├─ Compress/CodecExports.cpp  — Codec exports          │
│  └─ Compress/DllExports*.cpp   — COM-style factories    │
├─────────────────────────────────────────────────────────┤
│  C Layer: D:\workspace\7zip\C\                          │
│  ├─ Lzma*.c, LzFind*.c, Lzma2*.c — LZMA SDK (C)       │
│  ├─ 7z*.c, 7zArcIn.c, 7zDec.c     — 7z format decoder │
│  ├─ Ppmd*.c, Bra*.c, Delta.c       — Other codecs (C)  │
│  ├─ Aes.c, Sha*.c, Md5.c, Blake2s.c — Crypto           │
│  ├─ ZstdDec.c                       — Zstd decoder      │
│  └─ MtCoder.c, MtDec.c             — Multithreading     │
├─────────────────────────────────────────────────────────┤
│  Assembly: Asm/x86/, Asm/arm/, Asm/arm64/               │
│  Optimized hot paths (CRC, LZMA decode, AES, SHA, etc.) │
└─────────────────────────────────────────────────────────┘
```

### Plugin System (`Z7_EXTERNAL_CODECS`)
- **7z.dll** acts as a shared plugin library loaded by `7z.exe`, `7zG.exe`, `7zFM.exe`
- `CCodecs` class (in `UI/Common/LoadCodecs.*`) manages:
  1. **Formats** — internal + external archive handlers
  2. **Codecs** — external codecs from DLLs
  3. **Hashers** — external hashers from DLLs
- Internal codecs use static registration (global constructors with `REGISTER_CODEC*` macros)
- External codecs loaded via `LoadDll()`, `LoadDllsFromFolder()`
- Two ways to pass codec info to plugins:
  1. `ISetCompressCodecsInfo` interface on handler
  2. `SetCodecs` function pointer from DLL

### COM-Style Interface System
All interfaces derive from `IUnknown` and use `Z7_DECL_IFACE_7ZIP` macro (custom COM):
- **IStream hierarchy**: `ISequentialInStream` → `IInStream`, `ISequentialOutStream` → `IOutStream`
- **ICoder hierarchy**: `ICompressCoder` (1:1), `ICompressCoder2` (M:N), `ICompressFilter`
- **IArchive**: `IInArchive`, `IOutArchive`
- **IProgress**: `IProgress`, `ICompressProgressInfo`

### Key Design Patterns
1. **Static Registration** — Codecs/archives register themselves at startup via global constructor calls to `RegisterCodec()`/`RegisterArc()`
2. **Conditional Extract-Only** — `Z7_EXTRACT_ONLY` define removes encoder code for reduced binary size (used in `7zr.exe`, SFX modules)
3. **Dual C/C++ Implementation** — Performance-critical codecs (LZMA, CRC, SHA, AES) have C implementations in `C/` and optional assembly overrides in `Asm/`
4. **Coder Chains** — `CoderMixer2` in `Archive/Common/` chains filters + codecs for folder-based decompression

---

## 7. Start Here

To understand the 7z archive format decode pipeline:
1. **`CPP/7zip/Archive/7z/7zDecode.cpp`** — the decoder chain assembly for a 7z folder
2. **`CPP/7zip/Archive/7z/7zIn.cpp`** — the 7z format parser (reads headers, pack positions, folder definitions)
3. **`CPP/7zip/Compress/LzmaDecoder.cpp`** — the LZMA codec wrapper that calls into `C/LzmaDec.c`
4. **`CPP/7zip/UI/Common/LoadCodecs.h`** — the codec loading and dispatch layer

To understand the Console app entry:
- **`CPP/7zip/UI/Console/MainAr.cpp`** → `main()` → `Main2()` in `UI/Common/ArchiveCommandLine.cpp`

---

## 8. Constraints & Open Questions

- **ZSTD**: Encoder is not present in `Compress/` (only `ZstdDecoder`). Conditional `Z7_USE_ZSTD_COMPRESSION` in `ZstdHandler.cpp` controls outbound support.
- **RAR**: All decoders only (RAR1/2/3/5). RAR3 includes `Rar3Vm.cpp` for RAR VM execution.
- **Deflate64**: Uses the same decoder file as Deflate with `CCOMCoder64()` constructor variant.
- **Multithreading**: Codec-level MT via `Lzma2*` (stream-level) and C-level `MtCoder.c` / `MtDec.c`.
- **LZMA SDK**: The `C/` directory is the canonical LZMA SDK; the `CPP/` wrappers delegate to it for all core compression.
