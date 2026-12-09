---
source: 7-Zip 26.02 源码 (7-zip.org)
date: 2026-07-12
tags: [type/source-analysis, entity/7-zip, domain/compression, domain/systems/performance, domain/systems]
---

# 7-Zip 源码分析：算法、工程与开源启示

> 基于 7-Zip 26.02 正式版源码（下载自 7-zip.org），Igor Pavlov 自 1999 年开发至今。

---

## 一、压缩算法篇

### 1.1 LZMA — 三合一套件

```mermaid
flowchart TB
    subgraph Input[输入数据]
        A[原始文件]
    end

    subgraph Phase1[Phase 1: LZ77 匹配查找]
        B[Hash Chain / Binary Tree<br/>查找最长重复序列]
        B --> C[输出 distance + length 对]
    end

    subgraph Phase2[Phase 2: 马尔可夫链建模]
        D[上下文概率模型<br/>lc=3 / lp=0 / pb=2 → 768 模型]
        C --> D
        D --> E[每个 bit 独立概率估算<br/>11-bit 精度]
    end

    subgraph Phase3[Phase 3: Range Encoder]
        F[32-bit 整数算术编码<br/>接近熵极限]
        E --> F
    end

    F --> G[压缩流]

    style Input fill:#e1f5fe
    style Phase1 fill:#fff3e0
    style Phase2 fill:#f3e5f5
    style Phase3 fill:#e8f5e9
```

**三个技术创新点：**

**① LZ77 + 大字典** — 最大 4GB 字典（传统 LZ77 仅几 KB），4 种匹配查找模式（BT2/BT3/BT4/HC4），BT4 压缩率最高

**② Bit-level 马尔可夫链** — 不是对整个符号建模，而是对**每一个 bit**建立上下文概率。默认 768 个独立概率模型 ≈ 1KB 状态

**③ Range Encoder** — 32-bit 整数算术编码，比 Huffman 更接近熵极限，无需 byte 对齐

### 1.2 LZMA vs LZMA2

```mermaid
flowchart LR
    subgraph LZMA[LZMA]
        L1[单一字典<br/>全数据流]
        L2[单线程顺序压缩]
        L3[压缩率略高]
    end

    subgraph LZMA2[LZMA2]
        M1[分块字典<br/>每块可更换]
        M2[多线程并行<br/>块级并行]
        M3[支持流式 + 空洞]
    end

    L1 ---|vs| M1
    L2 ---|vs| M2
    L3 ---|vs| M3
```

LZMA2 将数据切分为多个 chunk，每个 chunk 独立字典，`Lzma2DecMt.c` → `CMtDec` 框架做多线程解码。

### 1.3 BCJ/BCJ2 — 可执行文件预处理器

7-Zip 压缩 .exe/.dll 碾压 WinRAR 的关键：

```mermaid
flowchart TB
    subgraph InputPE[PE 文件输入]
        PE1[call / jmp / mov 指令混合<br/>x86 32-bit 相对偏移]
    end

    subgraph BCJ2[BCJ2 四流分离]
        direction TB
        S0[流 0: 非 call/jmp 指令] --> C0[LZMA 压缩]
        S1[流 1: call/jmp 目标低 16bit] --> C1[LZMA 压缩]
        S2[流 2: call/jmp 目标高 16bit] --> C2[Copy 直通]
        S3[流 3: x86 指令前缀] --> C3[Copy 直通]
    end

    InputPE --> BCJ2
    C0 & C1 & C2 & C3 --> Out[压缩输出]

    style S0 fill:#e3f2fd
    style S1 fill:#e3f2fd
    style S2 fill:#fff9c4
    style S3 fill:#fff9c4
    style C0 fill:#c8e6c9
    style C1 fill:#c8e6c9
```

BCJ（单流版本）：将 x86 32-bit 相对偏移地址转为绝对值 → 增加 LZ 匹配率

### 1.4 多算法混合架构（Coder Chain）

```mermaid
flowchart LR
    subgraph Chain[编码链示例]
        In[输入] --> BCJ2
        BCJ2 -->|流 0| LZMA1[LZMA]
        BCJ2 -->|流 1| LZMA2[LZMA]
        BCJ2 -->|流 2| Copy1[Copy]
        BCJ2 -->|流 3| Copy2[Copy]
        LZMA1 & LZMA2 & Copy1 & Copy2 --> Mix[CoderMixer2 M:N 合并] --> Out[压缩流]
    end

    subgraph Ext[可扩展架构]
        direction LR
        Delta[Delta Filter]
        AES[AES256]
        PPMd[PPMd]
    end

    Chain --- Ext
```

`CoderMixer2`（`Archive/Common/CoderMixer2.cpp`）管理任意编码器链的 M:N 输入输出映射

### 1.5 7z 格式设计

```mermaid
mindmap
  root((7z Format))
    固态压缩
      所有文件连续压缩
      跨文件重复数据利用
    可扩展结构
      Codec ID + Parameters
      新算法无需改格式
    安全
      AES-256 + LZMA 链
      SHA-256 完整性校验
    快速浏览
      分块 Header 设计
      不解压即可列目录
```

---

## 二、软件工程篇

### 2.1 四层架构

```mermaid
flowchart TB
    subgraph UI[UI 层]
        direction LR
        Console[7z.exe<br/>MainAr.cpp] --> GUI[7zG.exe<br/>FM]
    end

    subgraph Engine[引擎层<br/>CPP/7zip/]
        direction LR
        Archive[Archive/*<br/>格式处理] --> Compress[Compress/*<br/>编解码器]
    end

    subgraph Core[C 核心层<br/>C/]
        direction LR
        LZMA[Lzma*.c<br/>LZMA SDK] --> Support[7z*.c / Aes*.c / Sha*.c<br/>格式+加密+哈希]
    end

    subgraph Asm[汇编层]
        direction LR
        X86[Asm/x86/<br/>CRC/AES/LZMA/SHA] --> ARM[Asm/arm64/<br/>LZMA Decode]
    end

    UI --> Engine
    Engine --> Core
    Core --> Asm
```

**三种二进制构建：**

```mermaid
flowchart LR
    subgraph Full[7z.exe]
        F1[全部 100+ 格式]
        F2[全部编解码器]
        F3[全部 UI 功能]
    end

    subgraph Standalone[7za.exe]
        S1[仅 7z 格式]
        S2[全部编解码器]
        S3[独立分发]
    end

    subgraph Lite[7zr.exe]
        L1[Z7 EXTRACT_ONLY]
        L2[仅解压]
        L3[嵌入式 SFX]
    end

    Full --> Standalone --> Lite
```

### 2.2 Plugin 架构 — 编译期注册

```mermaid
flowchart TB
    subgraph Dev[开发者添加新 Codec]
        Dev1[实现 ICompressCoder] --> Dev2[写一行注册宏]
        Dev2 -->|REGISTER_CODEC_E| Dev3[全局静态构造函数]
    end

    subgraph Compile[编译期]
        Dev3 -.-> Comp1[自动注入 CCodecs 管理器]
        Comp1 -->|Z7_EXTRACT_ONLY?| Branch{ }
        Branch -->|是| OnlyDec[仅注册解码器]
        Branch -->|否| FullReg[注册编+解码器]
    end

    subgraph Runtime[运行时]
        OnlyDec --> Load[7z.exe 启动]
        FullReg --> Load
        Load --> Dispatch[按 MethodId 查找]
        Dispatch --> Use[调用 Code 接口]
    end

    style Dev fill:#e8f5e9
    style Compile fill:#fff3e0
    style Runtime fill:#e3f2fd
```

```cpp
// ICompressCoder — 所有编解码器的共同接口
struct ICompressCoder : public IUnknown {
    virtual HRESULT Code(ISequentialInStream *inStream,
        ISequentialOutStream *outStream,
        const UInt64 *inSize, const UInt64 *outSize,
        ICompressProgressInfo *progress) = 0;
};

// 一行注册宏
REGISTER_CODEC_E(LZMA, LzmaDecoder(), LzmaEncoder(), 
    Z7_LZMA_METHOD_ID, "LZMA")
```

**关键设计：** 编译期静态注册 → 启动时全局构造函数自动注入 CCodecs。避免运行时配置文件，零开销，完全解耦格式与算法。

### 2.3 跨平台策略

```mermaid
flowchart LR
    subgraph Cross[跨平台策略]
        direction TB
        C[C 核心 纯 ANSI-C<br/>任何 C89 编译器] --> CPP[C++ 引擎<br/>Win32 API + 条件编译]
        CPP --> AsmP[汇编优化<br/>每平台独立 asm 文件<br/>x86 / arm / arm64]
        AsmP --> Build[构建<br/>每平台独立 Makefile]
    end
```

### 2.4 性能优化三层次

```mermaid
flowchart TB
    subgraph L1[算法级]
        A1[LZMA2 多线程<br/>MtCoder / MtDec]
        A2[可配置字典大小<br/>64KB - 4GB]
        A3[匹配查找器选择<br/>HC4 快 / BT4 高压缩比]
    end

    subgraph L2[C 级编译优化]
        B1[Z7 LZMA SIZE OPT<br/>牺牲速度换体积]
        B2[Z7 LZMA PROB32<br/>32-bit 概率表]
        B3[双分配器<br/>alloc + allocBig]
        B4[Large RAM Pages<br/>2MB 大页]
    end

    subgraph L3[汇编级]
        C1[LzmaDecOpt.asm<br/>解码热循环 2-3x 加速]
        C2[7zCrcOpt.asm<br/>SSE4.2 CRC32]
        C3[AesOpt.asm<br/>AES-NI 指令]
        C4[Sha256Opt.asm<br/>SSE2/SHANI/AVX2]
        C5[LzFindOpt.asm<br/>SSE2/AVX2 匹配查找]
    end

    L1 --> L2 --> L3
```

### 2.5 内存管理

- 调用者提供分配器（`ISzAlloc`），解码器从不定义如何分配
- LZMA 解码器：字典 + 16KB（状态）
- LZMA 编码器：字典 × 11.5 + 6MB
- `NewHandler.cpp` 兼容 MSVC 6.0（不支持 `new` 异常）

---

## 三、开源启示篇

### 3.1 Igor Pavlov 的极简主义 (1999-2026)

```mermaid
flowchart LR
    subgraph Core[纯 C 核心]
        Core1[不依赖任何外部库]
        Core2[连 malloc 由调用者提供]
        Core3[可嵌入 从单片机到超算]
    end

    subgraph Spec[文档即规范]
        Spec1[DOC/7zFormat.txt<br/>完整二进制格式定义]
        Spec2[任何人可独立实现兼容编码器]
        Spec3[协议开源 = 生态自然形成]
    end

    subgraph SDK[分离式 SDK 发布]
        SDK1[LZMA SDK 独立发布]
        SDK2[嵌入只需 5 个 C 文件]
        SDK3[零依赖 零配置 无 C++ 运行时]
    end

    Core & Spec & SDK
```

### 3.2 值得学习的工程决策

```mermaid
flowchart TB
    subgraph D1[格式先于实现]
        7z[7z 规范文档] --> Eco[生态自然形成]
        Eco --> Adopt[几乎所有压缩软件支持 .7z]
    end

    subgraph D2[核心与 UI 分离]
        Clib[C 核心 LZMA SDK] --> Reuse[被 Linux 内核<br/>Andorid / macOS 复用]
        Cpp[C++ UI + ASM 优化] --> Users[用户直接使用]
    end

    subgraph D3[渐进式二进制]
        Full[7z.exe 全功能] --> SA[7za.exe 独立版]
        SA --> Lite[7zr.exe 精简解压]
    end

    D1 & D2
```

### 3.3 对做好开源的四个启发

```mermaid
mindmap
  root((开源启示))
    API 最小表面
      LzmaDecode + LzmaEnc Encode
      两个函数覆盖 90% 场景
      无全局状态
    编译期灵活性
      Z7 EXTRACT_ONLY 精简编译
      Z7 LZMA SIZE OPT 嵌入式优化
      预处理宏 = 零运行时开销
    渐进式测试
      CLI 基准测试 7z b
      压缩 → 解压 → CRC 比对
      算法正确性来自数学证明
    25 年单一作者节奏
      发布不频繁但可靠
      不追逐版本号
      源码是唯一真实来源
```

### 3.4 "不做什么"同样重要

| 不做的事   | 替代方案                | 效果         |
| ------ | ------------------- | ---------- |
| GUI 创新 | 保持经典 Win32 界面       | 精力全在压缩引擎   |
| 捆绑额外功能 | 无云同步/广告/工具栏         | 安装包 ~1.5MB |
| 追逐时髦算法 | Zstd 多年后才加入只读       | 不牺牲稳定性     |
| 改稳定接口  | LZMA SDK API 20 年不变 | 生态持续兼容     |

> **"让已经做好的事情变得更好，而不是去做更多的事情。"**
> — 这可能是 7-Zip 项目哲学的最好总结

---

## 四、技术参考：源码结构速查

> 本章节来自 `context.md`，用于快速定位源码文件与理解项目结构。

### 4.1 项目顶层结构

```
D:\workspace\7zip\
├── Asm/          — Assembly-optimized routines (x86, arm, arm64)
├── C/            — Pure C reference implementations (LZMA SDK core)
├── CPP/          — C++ wrapper: 7zip engine, archive handlers, UI
└── DOC/          — Documentation (formats, license, changelog)
```

### 4.2 CPP/7zip/Compress/ — 编解码器实现

#### 压缩编解码器（通过 REGISTER_CODEC_E / REGISTER_CODEC_2 宏注册）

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

#### 过滤器（通过 REGISTER_FILTER_E / REGISTER_FILTER 注册）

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

#### 注册机制
每个编解码器都有一个 `*Register.cpp` 文件，使用 `Common/RegisterCodec.h` 中的宏：
- `REGISTER_CODEC_E` — 根据 `Z7_EXTRACT_ONLY` 宏决定仅解压或完整功能
- `REGISTER_CODEC_2` — 显式注册解码器 + 编码器（总是两者都有）
- `REGISTER_CODECS_VAR` + `REGISTER_CODECS` — 编解码器家族的批量注册
- `REGISTER_FILTER_E` — 用于过滤器（实现 `ICompressFilter`，而非 `ICompressCoder`）
- 静态全局构造函数模式：注册结构体的构造函数在启动时调用 `RegisterCodec()`

方法 ID 为 `UInt64`（`Common/MethodId.h` 中的 `CMethodId` typedef）。

### 4.3 CPP/7zip/Archive/ — 档案格式处理器

#### 带子目录的档案格式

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

#### 单文件档案处理器（独立 .cpp 文件）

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
| `UefiHandler.cpp` | UEFIc / UEFIf | .scap .uefif | Read only |

#### Archive/Common/ 共享组件
- `CoderMixer2.*` — 管理文件夹解码的编解码器链
- `HandlerOut.*` — 带输出的档案处理器基类
- `ParseProperties.*` — 档案处理器的通用属性解析
- `InStreamWithCRC.*`, `OutStreamWithCRC.*`, `OutStreamWithSha1.*` — 带完整性校验的流包装器

### 4.4 CPP/7zip/Common/ — 关键接口与工具文件

#### 注册基础设施

| File | Purpose |
|---|---|
| `RegisterCodec.h` | `CCodecInfo` 结构体, `RegisterCodec()` API, REGISTER_CODEC_* 宏 |
| `RegisterArc.h` | `CArcInfo` 结构体, `RegisterArc()` API, REGISTER_ARC_* 宏 |
| `MethodId.h` | `CMethodId = UInt64` typedef |

#### 编解码器基础设施

| File | Purpose |
|---|---|
| `CreateCoder.h` / `CreateCoder.cpp` | `CCreatedCoder`, `CreateCoder_Id()`, `FindMethod_Index()`, `CExternalCodecs` 用于动态插件加载 |
| `FilterCoder.*` | 通用 filter-to-coder 包装器 |
| `CWrappers.*` | I/O 流包装器 |
| `MethodProps.*` | 压缩方法的属性解析 |

#### 流工具

| File | Purpose |
|---|---|
| `FileStreams.*` | `CInFileStream`, `COutFileStream` |
| `LimitedStreams.*` | 将读/写限制在特定范围内 |
| `StreamBinder.*` | 将输出流绑定到输入流 |
| `StreamObjects.*`, `StreamUtils.*` | `CBufInStream`, `CBufOutStream`, `CopyStream` |
| `InBuffer.*`, `OutBuffer.*` | 缓冲 I/O |

#### 进度

| File | Purpose |
|---|---|
| `ProgressUtils.*` | `CLocalProgress` — 本地进度报告 |
| `ProgressMt.*` | `CMtProgress` — 多线程进度 |

### 4.5 CPP/7zip/UI/Console/ — 控制台应用结构

#### 入口点

| File | Purpose |
|---|---|
| `Main.cpp` | Windows GUI 子系统控制台的 `WinMain` |
| `MainAr.cpp` | `main()` — 设置 `g_StdStream`/`g_ErrStream`, ISA 检查, NT 检查, Ctrl+C 处理, 调用 `Main2()` |
| `Main2()` | 定义在 `UI/Common/ArchiveCommandLine.cpp` |

#### UI/Common（Console/GUI/FileManager 共享）

| File | Purpose |
|---|---|
| `ArchiveCommandLine.*` | 解析 CLI 参数, `Main2()` 入口点 |
| `Extract.*` | 解压引擎 |
| `Update.*` | 更新/压缩引擎 |
| `OpenArchive.*` | 档案打开分发 |
| `LoadCodecs.*` | `CCodecs` 类 — 加载所有格式/编解码器/哈希插件 |
| `Bench.*` | 基准测试引擎 |
| `HashCalc.*` | 哈希/校验和引擎 |
| `ArchiveExtractCallback.*` | 控制台解压回调 |
| `CompressCall.*` / `CompressCall2.*` | 压缩调用包装器 |

#### Console 专属文件

| File | Purpose |
|---|---|
| `List.cpp` | `ListArchives()` — 档案列表输出 |
| `BenchCon.cpp` | 控制台基准测试 UI |
| `ExtractCallbackConsole.*` | 控制台进度回调 |
| `UpdateCallbackConsole.*` | 控制台更新回调 |
| `OpenCallbackConsole.*` | 控制台密码/卷提示 |
| `PercentPrinter.*` | `%%` 进度打印 |
| `ConsoleClose.*` | Ctrl+C 处理器 (`CCtrlHandlerSetter`) |
| `UserInputUtils.*` | 控制台 yes/no / 密码输入 |

### 4.6 Asm/x86/ — 汇编优化

| File | Purpose |
|---|---|
| `7zAsm.asm` | 通用 7z 汇编宏 |
| `7zCrcOpt.asm` | CRC32 优化（SSE4.2 CRC32 指令） |
| `AesOpt.asm` | AES-NI 优化轮函数 |
| `LzFindOpt.asm` | LZ 匹配查找器（SSE2/AVX2） |
| `LzmaDecOpt.asm` | LZMA 解码器热循环（手工调优） |
| `Sha1Opt.asm` | SHA-1（SSE2 / SHANI） |
| `Sha256Opt.asm` | SHA-256（SSE2 / SHANI / AVX2） |
| `Sort.asm` | 排序（双调排序） |
| `XzCrc64Opt.asm` | XZ 的 CRC64（SSE4.2 CRC32C 指令用于 CRC64） |

#### Asm/arm/ 与 Asm/arm64/
- `arm/7zCrcOpt.asm` — ARM CRC32 通过 CRC32 指令
- `arm64/7zAsm.S`, `arm64/LzmaDecOpt.S` — ARM64 LZMA 解码器 + 宏

### 4.7 架构概览补充

#### 分层（与 2.1 节呼应）

```
┌─────────────────────────────────────────────────────────┐
│  UI Layer: Console (7z.exe) / GUI (7zG.exe) / FM        │
│  ├─ UI/Console/   — CLI entry point (MainAr.cpp → Main2)│
│  ├─ UI/FileManager — Windows Explorer-like shell        │
│  └─ UI/Common/    — Shared: LoadCodecs, Extract, Update │
├─────────────────────────────────────────────────────────┤
│  Engine Layer: CPP/7zip/                                │
│  ├─ Archive/*/  — Format-specific IInArchive/IOutArchive│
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

#### 插件系统 (`Z7_EXTERNAL_CODECS`)
- **7z.dll** 作为共享插件库，被 `7z.exe`, `7zG.exe`, `7zFM.exe` 加载
- `CCodecs` 类（在 `UI/Common/LoadCodecs.*` 中）管理：
  1. **Formats** — 内部 + 外部档案处理器
  2. **Codecs** — 来自 DLL 的外部编解码器
  3. **Hashers** — 来自 DLL 的外部哈希器
- 内部编解码器使用静态注册（带 `REGISTER_CODEC*` 宏的全局构造函数）
- 外部编解码器通过 `LoadDll()`, `LoadDllsFromFolder()` 加载
- 两种将编解码器信息传递给插件的方式：
  1. 处理器上的 `ISetCompressCodecsInfo` 接口
  2. DLL 的 `SetCodecs` 函数指针

#### COM 风格接口系统
所有接口均派生自 `IUnknown`，使用 `Z7_DECL_IFACE_7ZIP` 宏（自定义 COM）：
- **IStream 层次结构**：`ISequentialInStream` → `IInStream`, `ISequentialOutStream` → `IOutStream`
- **ICoder 层次结构**：`ICompressCoder` (1:1), `ICompressCoder2` (M:N), `ICompressFilter`
- **IArchive**：`IInArchive`, `IOutArchive`
- **IProgress**：`IProgress`, `ICompressProgressInfo`

#### 关键设计模式
1. **静态注册** — 编解码器/档案在启动时通过全局构造函数调用 `RegisterCodec()`/`RegisterArc()` 自我注册
2. **条件仅解压** — `Z7_EXTRACT_ONLY` 宏移除编码器代码以减小二进制体积（用于 `7zr.exe`, SFX 模块）
3. **C/C++ 双实现** — 性能关键编解码器（LZMA, CRC, SHA, AES）在 `C/` 中有 C 实现，在 `Asm/` 中有可选的汇编覆盖
4. **编解码器链** — `Archive/Common/` 中的 `CoderMixer2` 为基于文件夹的解压链接过滤器 + 编解码器

### 4.8 起点推荐

要理解 7z 档案格式解码管道：
1. **`CPP/7zip/Archive/7z/7zDecode.cpp`** — 7z 文件夹的解码器链组装
2. **`CPP/7zip/Archive/7z/7zIn.cpp`** — 7z 格式解析器（读取头部、包位置、文件夹定义）
3. **`CPP/7zip/Compress/LzmaDecoder.cpp`** — 调用 `C/LzmaDec.c` 的 LZMA 编解码器包装器
4. **`CPP/7zip/UI/Common/LoadCodecs.h`** — 编解码器加载和分发层

要理解 Console 应用入口：
- **`CPP/7zip/UI/Console/MainAr.cpp`** → `main()` → `Main2()` in `UI/Common/ArchiveCommandLine.cpp`

### 4.9 约束与待确认问题

- **ZSTD**：`Compress/` 中没有编码器（只有 `ZstdDecoder`）。`ZstdHandler.cpp` 中的条件宏 `Z7_USE_ZSTD_COMPRESSION` 控制出站支持。
- **RAR**：所有解码器均为只读（RAR1/2/3/5）。RAR3 包含用于 RAR VM 执行的 `Rar3Vm.cpp`。
- **Deflate64**：与 Deflate 使用相同的解码器文件，通过 `CCOMCoder64()` 构造函数变体区分。
- **多线程**：通过 `Lzma2*`（流级别）和 C 级别 `MtCoder.c` / `MtDec.c` 实现编解码器级多线程。
- **LZMA SDK**：`C/` 目录是规范的 LZMA SDK；`CPP/` 包装器将所有核心压缩委托给它。

---

## 附录：关键文件索引

| 目的 | 文件 |
|------|------|
| LZMA 编码器 | `C/LzmaEnc.c` |
| LZMA 解码器 | `C/LzmaDec.c` |
| LZMA2 编码器（多线程） | `C/Lzma2Enc.c` |
| LZMA2 解码器（多线程） | `C/Lzma2DecMt.c` |
| LZ 匹配查找 | `C/LzFind.c`, `C/LzFindOpt.c` |
| 多线程框架 | `C/MtCoder.c`, `C/MtDec.c` |
| LZMA 解码汇编优化 | `Asm/x86/LzmaDecOpt.asm` |
| BCJ/BCJ2 预处理器 | `CPP/7zip/Compress/BcjCoder.*` |
| 7z 格式解析 | `CPP/7zip/Archive/7z/7zIn.cpp` |
| 7z 格式编码 | `CPP/7zip/Archive/7z/7zOut.cpp` |
| 编解码器注册 | `CPP/7zip/Common/RegisterCodec.h` |
| 插件加载机制 | `CPP/7zip/UI/Common/LoadCodecs.*` |
| 文件格式规范 | `DOC/7zFormat.txt` |
| 版本历史 | `DOC/src-history.txt` |
| 编解码器创建与查找 | `CPP/7zip/Common/CreateCoder.cpp` |
| 档案打开分发 | `CPP/7zip/UI/Common/OpenArchive.*` |
| 控制台入口 | `CPP/7zip/UI/Console/MainAr.cpp` |
| CLI 参数解析 | `CPP/7zip/UI/Common/ArchiveCommandLine.cpp` |
| 解压引擎 | `CPP/7zip/UI/Common/Extract.*` |
| 更新/压缩引擎 | `CPP/7zip/UI/Common/Update.*` |
