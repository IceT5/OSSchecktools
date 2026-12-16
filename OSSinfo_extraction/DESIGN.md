# 设计文档 (DESIGN.md)

本文档详细说明 OSS Information Extraction Tool 的核心设计逻辑、架构和模块说明。

## 目录

- [整体架构](#整体架构)
- [执行流程](#执行流程)
- [License提取设计](#license提取设计)
- [Copyright处理逻辑](#copyright处理逻辑)
- [参数处理逻辑](#参数处理逻辑)
- [嵌套目录检测](#嵌套目录检测)
- [模块详解](#模块详解)

---

## 整体架构

```
┌─────────────────────────────────────────────────────────────┐
│                        main.py (主入口)                      │
│                   参数解析 + 流程协调 + 错误处理               │
└─────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        ▼                     ▼                     ▼
┌───────────────┐    ┌───────────────┐    ┌───────────────┐
│ prerequisite  │    │    extract    │    │   scancode    │
│   环境检查    │    │   源码解压    │    │   扫描执行    │
└───────────────┘    └───────────────┘    └───────────────┘
                                                  │
        ┌─────────────────────────────────────────┤
        ▼                                         ▼
┌───────────────────┐                  ┌───────────────────┐
│ parse_and_        │                  │ license_          │
│ duplication       │                  │ extraction        │
│ Copyright处理     │                  │ License处理       │
└───────────────────┘                  └───────────────────┘
        │                                         │
        └─────────────────────┬───────────────────┘
                              ▼
                    ┌───────────────────┐
                    │ readme_opensource │
                    │   输出文件生成    │
                    └───────────────────┘
                              │
                              ▼
                    ┌───────────────────┐
                    │     cleanup       │
                    │   临时文件清理    │
                    └───────────────────┘
```

---

## 执行流程

```
输入参数解析
    │
    ▼
环境检查（scancode --version）
    │
    ▼
解压源码包（如需要）
    │
    ▼
嵌套目录检测
    │
    ▼
ScanCode扫描
    │
    ▼
Copyright提取 + 去重
    │
    ▼
License提取/校验
    │
    ▼
生成Readme.opensource
    │
    ▼
清理临时文件
```

---

## License提取设计

License提取是工具的核心功能，涉及文件识别、误匹配过滤和路径优先级处理三个关键环节。

### 1. License文件识别规则

工具首先需要识别哪些文件是潜在的license文件。

#### 文件名模式匹配

由 `is_license_file()` 函数实现，使用正则表达式匹配以下文件名模式：
- 通用模式：`LICENSE`, `COPYING`, `COPYRIGHT`, `NOTICE` 及其变体
- 许可证特定模式：`MIT`, `Apache`, `BSD`, `GPL`, `LGPL` 等

#### 目录识别

由 `is_license_directory()` 函数实现：
- 根目录下包含 "license" 字样的目录（如 `LICENSES/`, `license-texts/`）
- 该目录下的所有文件都被视为潜在的license文件

#### 扩展名过滤

支持的扩展名包括：
- 文档格式：`.txt`, `.md`, `.rst`, `.html`, `.asciidoc`
- 许可证特定：`.license`, `.header`, `.lesser`, `.gpl`, `.apache`, `.mit`
- 空扩展名：无扩展名的文件（如 `LICENSE`）

### 2. 误匹配过滤机制

工具采用两层保护机制过滤误匹配，确保只提取有效的license信息。

#### 第一层：路径有效性检查

由 `_is_valid_license_path()` 函数实现，只接受以下路径：
- 项目根目录下的license文件（如 `project/LICENSE`, `project/LICENSE.MIT`）
- 根目录下LICENSES目录中的文件（如 `project/LICENSES/MIT.txt`）

有效路径示例：
- `json-develop/LICENSE` ✓ 根目录下license文件
- `json-develop/LICENSE.MIT` ✓ 根目录下license文件
- `json-develop/LICENSES/CC0-1.0.txt` ✓ LICENSES目录下文件

无效路径示例：
- `json-develop/src/main.py` ✗ 非license文件
- `json-develop/docs/LICENSE` ✗ 非根目录或LICENSES目录
- `json-develop/subdir/LICENSES/xxx` ✗ LICENSES不是一级子目录

#### 第二层：匹配质量检查

由 `_find_license_by_path()` 函数实现：
1. 检查是否为 `.LICENSE` 规则匹配（ScanCode标识的完整license文本匹配）
2. 如果非 `.LICENSE` 规则匹配，检查匹配长度是否 >= 20字符
3. 不满足条件的判定为误匹配，返回None

有效匹配示例：
- LICENSE文件 + .LICENSE规则匹配 → 有效
- LICENSE文件 + 匹配长度 >= 20 → 有效

无效匹配示例：
- Makefile + 匹配长度 = 2 → 误匹配（第一层已过滤）
- 代码文件 + 匹配长度 = 200 → 误匹配（第一层已过滤）

#### 为什么两层保护是必要的？

第二层主要处理用户指定路径的场景。虽然第一层会检查用户指定的路径是否有效，但两层保护提供了双重保障：
1. 防止未来代码修改导致的漏洞
2. 提供更精确的匹配质量评估

### 3. License路径优先级处理

当项目中有多个相同类型的license文件时，工具按路径优先级自动选择。

由 `_get_license_path_priority()` 函数实现：

| 优先级 | 路径类型 | 示例 |
|--------|----------|------|
| 1（最高） | 根目录下的license文件 | `LICENSE.MIT` |
| 2 | LICENSES目录下的文件 | `LICENSES/MIT.txt` |
| 3（最低） | 其他目录的文件 | `docs/LICENSE` |

### 4. 非UTF-8 license名称修正

ScanCode按原始字节识别license。GBK等非UTF-8文件会被其内部按Latin-1误解码，
可能把标准许可证判成非SPDX的LicenseRef（例如双语木兰许可证被判成
`LicenseRef-scancode-mulanpsl-2.0-en`而非`MulanPSL-2.0`）。

`license_rescan.py` 在写报告前对最终选定的license记录做二次识别：

1. 只处理最终记录的`file`对应的文件；UTF-8文件直接跳过；
2. 用`_decode_license_text_with_status()`严格解码，替换解码或含NUL的文件跳过；
3. 把解码文本写成UTF-8临时副本，用ScanCode只扫描license（不带`-c`）；
4. pass2检出结果替换记录中的SPDX/表达式；检出失败保留第一遍结果；
5. 用户显式`-l`时跳过重扫，以用户名称为准。

`*_license`报告和`Readme.opensource`都从修正后的记录生成，两者名称一致。
`Full License Text`仍由`readme_opensource.py`从原文件解码输出，不受影响。
已知限制：UTF-16 LE+BOM等ScanCode零检出的文件不在最终记录中，无法通过
重扫修正，需要人工核对。

---

## Copyright处理逻辑

### 去重机制

由 `extract_and_duplicate_copyright()` 函数实现：
1. 从ScanCode扫描结果中提取所有copyright信息
2. 使用集合（Set）去除重复的copyright声明
3. 过滤掉文档文件（`.md`, `.rst`, `.txt`, `.adoc`, `.markdown`）中的copyright信息
4. 跳过license文件的copyright声明：license命名文件（`is_license_file`）且
   无后缀（LICENSE、COPYING）、后缀在`LICENSE_EXTENSIONS`内
   （COPYING.LESSER、LICENSE.MIT、LICENSE.html等）、后缀为SPDX版本
   限定符（LICENSE-2.0的`.0`、GPL-3.0-only的`.0-only`）或后缀为license
   类型限定符（COPYING.GPLv2的`.gplv2`、COPYING.DUAL的`.dual`）时，
   其版权声明不进项目版权（License段已承载全文）。例外：无后缀
   COPYRIGHT是项目自有署名（FreeBSD/NetBSD惯例），版权保留；`.py`、
   `.c`等源码后缀不受影响
5. 按路径跳过license目录内文件的copyright声明（`is_in_root_license_directory`）：
   项目根一级license目录（含license字样，如`LICENSES/`）内的文件，即使
   命名不含license关键词（如`LICENSES/Unicode-DFS-2016`），其版权同样
   来自license全文，不进项目版权；三方汇编目录（`third_party_licenses/`等）
   同样适用——与三方排除精神一致，三方汇编内容不作为项目自有信息。
   路径契约与License段收录的一级目录规则、`_is_valid_license_path`的
   深度>=3分支一致（ScanCode记录以扫描根目录名开头，剥离`-extract`
   前缀后`parts[1]`才是一级目录；深度<=2时根目录名本身可能含license
   字样，如`license-checker-1.0/README`，不启用目录判定避免误伤）

### 过滤原因

文档文件通常是代码文件的衍生品，其中的copyright信息与代码文件中的声明相同。过滤文档文件可以：
- 减少重复信息
- 提高提取效率
- 保持输出的简洁性

### 扫描结果保留

保留 ScanCode `copyrights` 中的非空声明，再去除两端空白并去重。有效声明可能使用 `copr.` 或 `(c)`，因此不要求包含英文 "copyright" 单词。扫描器负责识别版权信息，后处理保留其识别结果。

---

## 参数处理逻辑

### License参数组合处理

由 `process_license_params()` 函数实现：

| License名称 | License路径 | 处理逻辑 |
|-------------|-------------|----------|
| 未填写 | 未填写 | 执行完整license提取，输出所有检测到的license |
| 已填写 | 未填写 | 查找与指定名称匹配的license文件路径 |
| 未填写 | 已填写 | 从指定路径提取license名称 |
| 已填写 | 已填写 | 跳过license提取，直接使用填入的参数并进行一致性校验 |

### 一致性校验流程

当同时指定license名称和路径时：

1. **文件存在性检查**：验证指定的license文件路径是否存在
2. **license一致性检查**：验证指定路径的文件是否与指定的license名称匹配
3. **不匹配处理**：如果不匹配，输出警告提示用户人工核对，但仍使用用户提供的参数继续执行

---

## 嵌套目录检测

### 问题背景

源码包解压后可能出现嵌套目录结构：
```
package.zip-extract/
└── package-1.0.0/
    ├── LICENSE
    ├── src/
    └── ...
```

如果直接使用 `package.zip-extract` 作为根目录，会导致license文件路径识别错误。

### 解决方案

在 `main.py` 的 `main()` 函数中实现：检测解压根目录下是否只有一个子目录：
- 如果是，则使用该子目录作为真正的项目根目录
- 否则，使用解压根目录作为项目根目录

---

## 模块详解

### main.py - 主入口模块

工具主入口，负责：
- 解析命令行参数
- 协调整个提取流程
- 处理嵌套目录检测
- 错误处理和清理

**核心函数：**
- `parse_args()`：解析命令行参数
- `print_guide()`：打印详细使用指南
- `main()`：主流程入口

---

### prerequisite.py - 环境检查模块

环境检查模块，使用 `scancode --version` 命令验证运行环境是否具备运行条件。

**核心函数：**
- `check_scancode_available()`：检查scancode是否可用

---

### extract.py - 源码包解压模块

源码包解压模块，使用scancode-toolkit中的extractcode功能对源码包进行提取。如被测目标已经是源码目录，会自动跳过提取环节。

**核心函数：**
- `run_extractcode(target_path)`：执行源码包解压

**支持的压缩格式：**
- `.zip`, `.tar`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.tbz2`

---

### scancode.py - 扫描模块

扫描模块，调用scancode工具对项目中全量copyright和license信息进行扫描，生成JSON格式的扫描结果。

**核心函数：**
- `run_scancode(target_path, output_json, scan_license)`：执行扫描

---

### parse_and_duplication.py - Copyright处理模块

Copyright处理模块，负责：
- 从扫描结果中提取copyright信息
- 去除重复的copyright声明
- 过滤文档文件中的copyright信息
- 跳过license文件的copyright声明（无后缀、LICENSE_EXTENSIONS后缀、
  SPDX版本限定符后缀、license类型限定符后缀四种形态；无后缀COPYRIGHT
  例外保留）

**核心函数：**
- `extract_and_duplicate_copyright(result_json, output_txt)`：提取并去重copyright信息

---

### license_extraction.py - License处理模块
License处理模块，是工具的核心模块之一。

**核心功能：**
- 自动提取：从根目录下license相关文件中提取license信息
- 按名称查找：根据用户提供的license名称查找对应的文件路径
- 按路径提取：根据用户提供的文件路径提取license名称
- 误匹配过滤：两层保护机制过滤非完整license文本的误报
- 参数校验：验证用户提供的license名称和路径是否一致

**核心函数：**
- `is_license_file(filename)`：判断文件名是否是license相关文件
- `is_license_directory(dirname)`：判断目录名是否包含license字样
- `get_license_files_from_root(root_path)`：获取项目根目录下的license相关文件
- `extract_licenses(result_json, output_txt, root_path)`：从scancode结果中提取license信息
- `process_license_params(result_json, root_path, license_name, license_path)`：根据用户参数处理license
- `write_license_report(output_txt, software_name, software_version, license_records)`：写入license报告

---

### license_rescan.py - License名称重扫模块

对最终选定的非UTF-8 license文件做二次识别，修正ScanCode因编码误解产生的
错误SPDX名称；只修改记录中的名称/表达式，不改变全文来源。

**核心函数：**
- `rescan_license_records(license_records, root_path, jobs, max_in_memory, user_license_name)`：重扫并原地修正记录

---

### readme_opensource.py - 输出模块

输出模块，生成标准格式的Readme.opensource文件，包含软件名称、版本、copyright声明和完整license文本。

**核心函数：**
- `write_readme_opensource(output_path, software_name, software_version, copyright_records, license_records, root_path)`：生成Readme.opensource文件

---

### cleanup.py - 清理模块

清理模块，自动删除工具执行过程中产生的过程文件。

**核心函数：**
- `cleanup_extract_dir(extract_dir)`：清理解压目录

**清理策略：**
- 正常执行完成后自动清理
- 执行出错时保留临时文件以便调试

---

### logger.py - 日志模块

日志模块，提供分级日志输出功能。

**日志级别：**
| 级别 | 说明 |
|------|------|
| DEBUG | 调试信息 |
| INFO | 一般信息 |
| OK | 成功信息 |
| WARN | 警告信息 |
| ERROR | 错误信息 |

**环境变量控制：**
- `LOG_LEVEL=DEBUG`：显示全部日志
- `LOG_LEVEL=QUIET`：只显示ERROR日志
- 默认：显示INFO, OK, WARN, ERROR

---

### config.py - 配置模块

配置模块，集中管理工具的所有配置常量。

**配置项：**
| 常量名 | 说明 |
|--------|------|
| `EXPECTED_SCANCODE_VERSION` | ScanCode 版本要求 |
| `LICENSE_FILE_PATTERNS` | License 文件名匹配模式（正则表达式列表） |
| `LICENSE_EXTENSIONS` | License 文件扩展名集合 |
| `COPYRIGHT_IGNORED_SUFFIXES` | Copyright 提取时忽略的文件扩展名 |

**设计优势：**
- 配置集中管理，便于维护
- 支持快速扩展新的 license 模式
- 方便后续添加更多配置项

---

### __init__.py - 包初始化

工具包初始化文件，定义包版本信息。

---

### __main__.py - 命令行入口

支持通过 `python -m ossinfo_extraction` 方式运行工具。
