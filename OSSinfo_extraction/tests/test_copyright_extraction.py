# Copyright (c) 2026 IceT5. All rights reserved
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""copyright提取（extract_and_duplicate_copyright）的单元测试。

核心行为：保留ScanCode检出的有效版权声明（不按"copyright"关键字二次过滤），
含(c)/copr./Copyright (C)等真实书写形式，以及拉丁、中日韩、西里尔、希腊、
阿拉伯、泰、印地等文字的holder；过滤仅有单字母/纯数字的明显误报
（如C宏中被误识别的 ``(c) (c) L``）；去重且保持首次出现顺序；文档类后缀跳过。
"""

import pytest

from ossinfo_extraction.parse_and_duplication import (
    _is_meaningful_copyright,
    extract_and_duplicate_copyright,
)


def fcopy(path, *statements):
    return {"path": path, "copyrights": [{"copyright": s} for s in statements]}


def test_all_statement_forms_preserved(tmp_path):
    """(c)/copr./Copyright (C)等不含copyright单词的声明不被过滤。"""
    data = {"files": [
        fcopy("a.c", "Copyright (c) 2007-2024 SampleLib Dev Team"),
        fcopy("b.c", "(c) 2025 Helper Corp. All rights reserved."),
        fcopy("c.c", "copr. 2019 Vendor GmbH"),
        fcopy("d.h", "Copyright (C) 2021-2024 Acme Systems, Inc."),
    ]}
    out = tmp_path / "copyright.txt"
    records = extract_and_duplicate_copyright(data, out)
    assert records == [
        "Copyright (c) 2007-2024 SampleLib Dev Team",
        "(c) 2025 Helper Corp. All rights reserved.",
        "copr. 2019 Vendor GmbH",
        "Copyright (C) 2021-2024 Acme Systems, Inc.",
    ]
    assert out.read_text(encoding="utf-8") == "".join(r + "\n" for r in records)


def test_statement_field_fallback(tmp_path):
    """copyright字段缺失时回退statement字段。"""
    data = {"files": [
        {"path": "a.c", "copyrights": [{"statement": "(c) 2020 Foo"}]},
    ]}
    records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
    assert records == ["(c) 2020 Foo"]


def test_empty_values_dropped(tmp_path):
    data = {"files": [
        {"path": "a.c", "copyrights": [{"copyright": ""}, {"copyright": "   "}, {}]},
    ]}
    assert extract_and_duplicate_copyright(data, tmp_path / "o.txt") == []


def test_dedup_keeps_first_order(tmp_path):
    data = {"files": [
        fcopy("a.c", "(c) 2020 Foo"),
        fcopy("b.c", "(c) 2020 Foo", "(c) 2021 Bar"),
        fcopy("c.c", "(c) 2020 foo"),  # 精确字符串不同，视为不同记录
    ]}
    records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
    assert records == ["(c) 2020 Foo", "(c) 2021 Bar", "(c) 2020 foo"]


def test_doc_suffixes_skipped(tmp_path):
    """文档类后缀（全集）中的声明跳过，含大写后缀。"""
    suffixes = [".md", ".rst", ".txt", ".adoc", ".markdown"]
    data = {"files": [
        fcopy(f"doc{suffix}", f"(c) 2020 Doc {suffix}") for suffix in suffixes
    ] + [fcopy("UPPER.MD", "(c) 2020 Upper Doc"), fcopy("src/code.c", "(c) 2020 Code Writer")]}
    records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
    assert records == ["(c) 2020 Code Writer"]


def test_copyright_field_wins_over_statement(tmp_path):
    """copyright与statement同时存在时优先copyright字段。"""
    data = {"files": [
        {"path": "a.c", "copyrights": [
            {"copyright": "Copyright (c) 2020 Foo", "statement": "statement text"}]},
    ]}
    records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
    assert records == ["Copyright (c) 2020 Foo"]


def test_whitespace_stripped(tmp_path):
    data = {"files": [fcopy("a.c", "   (c) 2020 Foo   ")]}
    assert extract_and_duplicate_copyright(data, tmp_path / "o.txt") == ["(c) 2020 Foo"]


def test_macro_false_positive_dropped(tmp_path):
    """ScanCode把C宏中的(c)==L误识别为(c) (c) L，应被过滤。"""
    data = {"files": [fcopy(
        "src/secinput.h",
        "Copyright (c) Huawei Technologies Co., Ltd. 2014-2020",
        "(c) (c) L",
    )]}
    records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
    assert records == ["Copyright (c) Huawei Technologies Co., Ltd. 2014-2020"]


def test_valid_non_keyword_forms_kept(tmp_path):
    """不含copyright单词但holder有效的中文/英文/(c)/copr.声明保留。"""
    data = {"files": [fcopy(
        "a.c",
        "(c) 1999 Entrust.net Limited",
        "(c) Casper da Costa-Luis casperdcl (https://github.com/casperdcl)",
        "copr. 2019 Vendor GmbH",
        "版权所有",
        "(c) 2020 华为",
    )]}
    records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
    assert records == [
        "(c) 1999 Entrust.net Limited",
        "(c) Casper da Costa-Luis casperdcl (https://github.com/casperdcl)",
        "copr. 2019 Vendor GmbH",
        "版权所有",
        "(c) 2020 华为",
    ]


def test_meaningless_fragments_dropped(tmp_path):
    data = {"files": [fcopy("a.c", "(c) 2020", "(c) A", "(c) (c) L")]}
    assert extract_and_duplicate_copyright(data, tmp_path / "o.txt") == []


def test_copyright_keyword_kept_even_with_short_holder(tmp_path):
    data = {"files": [fcopy("a.c", "Copyright (c) A")]}
    assert extract_and_duplicate_copyright(data, tmp_path / "o.txt") == ["Copyright (c) A"]


def test_statement_field_noise_dropped(tmp_path):
    data = {"files": [{"path": "a.c", "copyrights": [{"statement": "(c) (c) L"}]}]}
    assert extract_and_duplicate_copyright(data, tmp_path / "o.txt") == []


def test_noise_filtered_before_dedup(tmp_path):
    data = {"files": [
        fcopy("a.c", "(c) (c) L", "(c) 2020 Foo"),
        fcopy("b.c", "(c) 2020 Foo"),
    ]}
    assert extract_and_duplicate_copyright(data, tmp_path / "o.txt") == ["(c) 2020 Foo"]


# ScanCode 32.5.0在版权检测前会做toascii(translit=True)转写，实际扫描结果
# 多为ASCII（如"华为"->"Hua Wei"）；以下用例直接测试过滤器的Unicode防御能力，
# 避免上游改变转写行为时误删合法声明。
def test_non_latin_holders_kept(tmp_path):
    """西里尔、日文假名、谚文、希腊、泰、阿拉伯、印地等文字的声明保留。"""
    statements = [
        "© 2019 ООО «Ромашка»",
        "© 2018 ソフトウェア",
        "© 2020 한글",
        "© 2020 Ελληνική Εταιρεία",
        "© 2019 บริษัท",
        "© 2019 شركة",
        "© 2019 कंपनी",
        "© 2019 กิน",
        "© 2019 हिंदी",
    ]
    data = {"files": [fcopy("a.c", *statements, "(c) (c) L", "(c) 2020")]}
    records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
    assert records == statements


@pytest.mark.parametrize("value, expected", [
    ("(c) (c) L", False),
    ("(c) 2020", False),
    ("(c) A", False),
    ("", False),
    ("   ", False),
    ("©", False),
    ("(c) 1999 Entrust.net Limited", True),
    ("(c) Casper da Costa-Luis", True),
    ("copr. 2019 Vendor GmbH", True),
    ("版权所有", True),
    ("(c) 2020 华为", True),
    ("Copyright (c) A", True),
    ("© 2020 Bar Corp", True),
    ("(c) HP", True),
    ("© 2019 ООО «Ромашка»", True),
    ("© 2018 ソフトウェア", True),
    ("© 2020 한글", True),
    ("© 2020 Ελληνική Εταιρεία", True),
    ("© 2019 บริษัท", True),
    ("© 2019 شركة", True),
    ("© 2019 कंपनी", True),
    ("© 2019 กิน", True),
    ("© 2019 हिंदी", True),
    ("this project uses fonts", False),
    ("2020 Foo Bar", True),
    ("copr Foo Corp", True),
    ("Copyrighy Foo Corp", True),
    ("opylefted Foo Corp", True),
    ("copr A", False),
])
def test_is_meaningful_copyright(value, expected):
    assert _is_meaningful_copyright(value) is expected


class TestLicenseFileCopyrightSkip:
    """license文件内的版权声明不进项目版权（cann issue #611）。

    license命名文件与LICENSE.txt走后缀忽略列表的既有行为对齐：同一份
    文本因命名不同不再产生不同的版权归属。跳过覆盖四种形态——无后缀
    （LICENSE、COPYING）、license相关后缀（LICENSE.json、COPYING.LESSER、
    LICENSE.MIT、LICENSE.html等，走LICENSE_EXTENSIONS白名单）、SPDX
    版本限定符后缀（LICENSE-2.0的".0"、GPL-3.0-only的".0-only"）与
    license类型限定符后缀（COPYING.GPLv2的".gplv2"、COPYING.DUAL的
    ".dual"）。此外按路径判定：根一级license目录内的文件（含非标准命名，
    如LICENSES/Unicode-DFS-2016，PR #226 P2）跳过，三方汇编目录
    （third_party_licenses/等）同样适用。无后缀COPYRIGHT是项目自有署名
    （FreeBSD/NetBSD惯例），保留版权；.py/.c/.h等源码后缀的版权保留
    （防误伤锚定）。
    """

    def test_license_no_suffix_matches_txt_behavior(self, tmp_path):
        """LICENSE(无后缀)与LICENSE.txt同文本均不进版权，源码版权保留。"""
        data = {"files": [
            fcopy("proj/LICENSE", "Copyright (c) 2019 Upstream Corp"),
            fcopy("proj/LICENSE.txt", "Copyright (c) 2019 Upstream Corp"),
            fcopy("proj/src/main.c", "Copyright (c) 2024 Project Authors"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == ["Copyright (c) 2024 Project Authors"]

    def test_copying_no_suffix_skipped(self, tmp_path):
        """COPYING(无后缀)同样跳过。"""
        data = {"files": [fcopy("proj/COPYING", "Copyright (c) 1991 FSF")]}
        assert extract_and_duplicate_copyright(data, tmp_path / "o.txt") == []

    def test_notice_no_suffix_still_collected(self, tmp_path):
        """NOTICE(无后缀非license名)的版权维持收集（-p NOTICE场景锚定）。"""
        data = {"files": [fcopy("proj/NOTICE", "Copyright (c) 2020 Notice Holder")]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == ["Copyright (c) 2020 Notice Holder"]

    def test_license_named_with_license_extensions_skipped(self, tmp_path):
        """license相关后缀（LICENSE_EXTENSIONS白名单）均跳过版权。"""
        data = {"files": [
            fcopy("proj/LICENSE.json", "Copyright (c) 2019 A"),
            fcopy("proj/COPYING.LESSER", "Copyright (c) 1991 FSF"),
            fcopy("proj/LICENSE.MIT", "Copyright (c) 2019 B"),
            fcopy("proj/LICENSE.APACHE", "Copyright (c) 2004 ASF"),
            fcopy("proj/LICENSE.html", "Copyright (c) 2019 C"),
            fcopy("proj/src/main.c", "Copyright (c) 2024 Project Authors"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == ["Copyright (c) 2024 Project Authors"]

    def test_spdx_version_suffix_skipped(self, tmp_path):
        """SPDX版本限定符后缀（LICENSE-2.0的.0）跳过版权。"""
        data = {"files": [
            fcopy("proj/LICENSE-2.0", "Copyright (c) 2004 ASF"),
            fcopy("proj/GPL-3.0-only", "Copyright (c) 2007 FSF"),
            fcopy("proj/src/app.c", "Copyright (c) 2024 Project Authors"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == ["Copyright (c) 2024 Project Authors"]

    def test_license_type_qualifier_suffix_skipped(self, tmp_path):
        """license类型限定符后缀（COPYING.GPLv2的.gplv2、COPYING.DUAL的.dual）跳过版权。"""
        data = {"files": [
            fcopy("proj/COPYING.GPLv2", "Copyright (c) 2007 FSF"),
            fcopy("proj/COPYING.GPL2", "Copyright (c) 1991 FSF"),
            fcopy("proj/COPYING.DUAL", "Copyright (c) 2013 Intel"),
            fcopy("proj/COPYING.LGPLv2.1", "Copyright (c) 1999 FSF"),
        ]}
        assert extract_and_duplicate_copyright(data, tmp_path / "o.txt") == []

    def test_copyright_no_suffix_still_collected(self, tmp_path):
        """无后缀COPYRIGHT（FreeBSD/NetBSD项目自有署名）保留版权，不按license汇编跳过。"""
        data = {"files": [
            fcopy("proj/COPYRIGHT", "Copyright 1992-2026 The FreeBSD Project"),
            fcopy("proj/LICENSE", "Copyright (c) 1991 FSF"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == ["Copyright 1992-2026 The FreeBSD Project"]

    def test_source_code_suffix_still_collected(self, tmp_path):
        """.py/.c/.gradle等源码后缀的license命名文件版权保留（防误伤锚定）。"""
        data = {"files": [
            fcopy("proj/src/license.py", "Copyright (c) 2024 Tool Author"),
            fcopy("proj/src/copying.c", "Copyright (c) 2024 Driver Author"),
            fcopy("proj/license.gradle", "Copyright (c) 2024 Build Author"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == [
            "Copyright (c) 2024 Tool Author",
            "Copyright (c) 2024 Driver Author",
            "Copyright (c) 2024 Build Author",
        ]

    def test_header_and_reuse_override_files_still_collected(self, tmp_path):
        """license.h（C头文件）与main.py.license（REUSE覆盖文件）版权保留。"""
        data = {"files": [
            fcopy("proj/inc/license.h", "Copyright (c) 2024 Sdk Vendor"),
            fcopy("proj/src/main.py.license", "Copyright (c) 2024 Script Author"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == [
            "Copyright (c) 2024 Sdk Vendor",
            "Copyright (c) 2024 Script Author",
        ]

    def test_empty_and_missing_path_tolerated(self, tmp_path):
        """空path与缺path键的畸形记录不崩溃，版权照常提取（既有容错契约）。"""
        data = {"files": [
            fcopy("", "Copyright (c) 2020 A"),
            {"copyrights": [{"copyright": "Copyright (c) 2021 B"}]},
            fcopy("src/main.c", "Copyright (c) 2022 C"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == [
            "Copyright (c) 2020 A",
            "Copyright (c) 2021 B",
            "Copyright (c) 2022 C",
        ]

    def test_license_dir_nonstandard_name_skipped(self, tmp_path):
        """LICENSES/Unicode-DFS-2016类非标准命名（PR #226 P2）不再泄漏版权。"""
        data = {"files": [
            fcopy(
                "proj/LICENSES/Unicode-DFS-2016",
                "Copyright (c) 2013 Unicode, Inc.",
            ),
            fcopy("proj/LICENSES/custom/My-License", "Copyright (c) 2019 Custom Corp"),
            fcopy("proj/src/main.c", "Copyright (c) 2024 Project Authors"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == ["Copyright (c) 2024 Project Authors"]

    def test_third_party_dir_nonstandard_name_skipped(self, tmp_path):
        """三方汇编目录内非标准命名（third_party_licenses/Unicode-DFS-2016）同样跳过。"""
        data = {"files": [
            fcopy(
                "proj/third_party_licenses/Unicode-DFS-2016",
                "Copyright (c) 2013 Unicode, Inc.",
            ),
            fcopy("proj/src/main.c", "Copyright (c) 2024 Project Authors"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == ["Copyright (c) 2024 Project Authors"]

    def test_zip_extract_prefix_path_skipped(self, tmp_path):
        """-extract前缀形态（proj.zip-extract/proj/LICENSES/...）同样命中目录判定。"""
        data = {"files": [
            fcopy(
                "proj.zip-extract/proj/LICENSES/Unicode-DFS-2016",
                "Copyright (c) 2013 Unicode, Inc.",
            ),
            fcopy("proj/src/main.c", "Copyright (c) 2024 Project Authors"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == ["Copyright (c) 2024 Project Authors"]

    def test_two_segment_path_with_license_word_root_kept(self, tmp_path):
        """深度<=2不启用目录判定：根目录名含license字样时不误伤（防误伤锚定）。"""
        data = {"files": [
            fcopy("license-checker-1.0/README", "Copyright (c) 2020 Checker Author"),
            fcopy("mylicenses/main.py", "Copyright (c) 2021 App Author"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == [
            "Copyright (c) 2020 Checker Author",
            "Copyright (c) 2021 App Author",
        ]

    def test_three_segment_non_license_dir_still_collected(self, tmp_path):
        """三段路径但一级目录不含license字样（proj/src/main.py）版权保留。"""
        data = {"files": [
            fcopy("proj/src/main.py", "Copyright (c) 2024 App Author"),
            fcopy("proj/docs/notes", "Copyright (c) 2024 Docs Author"),
        ]}
        records = extract_and_duplicate_copyright(data, tmp_path / "o.txt")
        assert records == [
            "Copyright (c) 2024 App Author",
            "Copyright (c) 2024 Docs Author",
        ]

    def test_license_dir_source_file_skipped_by_dir_semantics(self, tmp_path):
        """license目录内源码文件（LICENSES/helper.py）版权跳过——目录语义优先的
        有意行为：REUSE规范要求LICENSES/目录不含license文本以外的文件，且
        License段（非三方时）已全文收录该文件内容。"""
        data = {"files": [
            fcopy("proj/LICENSES/helper.py", "Copyright (c) 2019 Helper Author"),
        ]}
        assert extract_and_duplicate_copyright(data, tmp_path / "o.txt") == []
