#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
M3U 频道分组与过滤脚本 (针对 shtv.m3u)
1. 读取 M3U 文件 (默认: ./shtv.m3u)
2. 过滤/删除购物类视频源
3. 只保留高清频道（过滤标清/普通频道）
4. 移除 tvg-logo 信息与首行 x-tvg-url，精简 M3U 体积
5. 清理频道名称中的 HD 字样 (如 CCTV-1HD -> CCTV-1, 东方卫视HD -> 东方卫视)
6. 将保留的高清频道分类为: CCTV、卫视、其他
7. 对每个分类按 tvg-name 进行自然排序
8. 填充并更新 group-title 参数
9. 按照 CCTV -> 卫视 -> 其他 的顺序输出 (默认: ./shtv.m3u)
"""

import argparse
import os
import re
import sys
from typing import Dict, List, Tuple


def is_shopping_channel(extinf_line: str) -> bool:
    """
    判断是否为购物频道
    匹配常见购物关键词：购物、商城、聚鲨、家有购物、风尚购物、快乐购、优品、SHOP等
    """
    m_name = re.search(r'tvg-name="([^"]*)"', extinf_line, re.IGNORECASE)
    tvg_name = m_name.group(1) if m_name else ""

    comma_idx = extinf_line.rfind(",")
    title = extinf_line[comma_idx + 1:].strip() if comma_idx != -1 else ""

    check_text = f"{tvg_name} {title}".upper()
    shopping_pattern = r"(?:购物|商城|聚鲨|家有购物|风尚购物|快乐购|优品|SHOP)"
    return bool(re.search(shopping_pattern, check_text, re.IGNORECASE))


def is_hd_channel(extinf_line: str, include_4k: bool = False) -> bool:
    """
    判断是否为高清频道:
    - 高清: 包含 HD, 高清, 1080
    - 若 include_4k 为 True，则同时包含 4K, 8K, UHD, 超高清
    - 否则 4K 频道不纳入高清
    """
    m_name = re.search(r'tvg-name="([^"]*)"', extinf_line, re.IGNORECASE)
    tvg_name = m_name.group(1) if m_name else ""

    comma_idx = extinf_line.rfind(",")
    title = extinf_line[comma_idx + 1:].strip() if comma_idx != -1 else ""

    check_text = f"{tvg_name} {title}".upper()

    if include_4k and re.search(r"(?:4K|8K|UHD|超高清)", check_text):
        return True

    if re.search(r"(?:4K|8K|UHD|超高清)", check_text):
        return False

    return bool(re.search(r"(?:HD|高清|1080)", check_text))


def classify_category(extinf_line: str) -> str:
    """
    将高清频道分类为: CCTV、卫视、其他
    """
    m_name = re.search(r'tvg-name="([^"]*)"', extinf_line, re.IGNORECASE)
    tvg_name = m_name.group(1) if m_name else ""

    comma_idx = extinf_line.rfind(",")
    title = extinf_line[comma_idx + 1:].strip() if comma_idx != -1 else ""

    check_text = f"{tvg_name} {title}".upper()

    # 1. CCTV 频道 (包含 CCTV、央视、CGTN)
    if re.search(r"(?:CCTV|央视|CGTN)", check_text):
        return "CCTV"

    # 2. 卫视频道 (包含 卫视)
    if "卫视" in check_text:
        return "卫视"

    # 3. 其它频道 (地方台、专业台、影院等)
    return "其他"


def remove_tvg_logo(extinf_line: str) -> str:
    """
    移除 EXTINF 行中的 tvg-logo 参数
    """
    extinf_line = re.sub(r'\s*tvg-logo="[^"]*"', '', extinf_line, flags=re.IGNORECASE)
    extinf_line = re.sub(r"\s*tvg-logo='[^']*'", '', extinf_line, flags=re.IGNORECASE)
    extinf_line = re.sub(r'\s*tvg-logo=[^\s,]+', '', extinf_line, flags=re.IGNORECASE)
    extinf_line = re.sub(r'\s+,', ',', extinf_line)
    return extinf_line


def remove_hd_suffix(text: str) -> str:
    """
    移除频道名称或 tvg-name 中的 HD 标识
    如: CCTV-1HD -> CCTV-1, 东方卫视HD -> 东方卫视
    """
    text = re.sub(r'[-_\s]*HD$', '', text, flags=re.IGNORECASE)
    text = re.sub(r'[-_\s]*HD(?=[-_\s])', '', text, flags=re.IGNORECASE)
    return text.strip()


def update_group_title(extinf_line: str, group: str) -> str:
    """
    更新或添加 EXTINF 行中的 group-title 参数
    """
    if re.search(r'group-title="[^"]*"', extinf_line):
        return re.sub(r'group-title="[^"]*"', f'group-title="{group}"', extinf_line)
    elif re.search(r"group-title='[^']*'", extinf_line):
        return re.sub(r"group-title='[^']*'", f"group-title='{group}'", extinf_line)
    elif re.search(r'group-title=[^\s,]+', extinf_line):
        return re.sub(r'group-title=[^\s,]+', f'group-title="{group}"', extinf_line)

    comma_idx = extinf_line.rfind(",")
    if comma_idx != -1:
        return f'{extinf_line[:comma_idx]} group-title="{group}"{extinf_line[comma_idx:]}'

    return f'{extinf_line} group-title="{group}"'


def natural_sort_key(entry_lines: List[str]):
    """
    按 tvg-name 的自然排序键 (支持数字智能排序，例如 CCTV1 -> CCTV2 -> CCTV10)
    """
    m = re.search(r'tvg-name="([^"]*)"', entry_lines[0], re.IGNORECASE)
    name = m.group(1) if m else ""
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', name)]


def process_m3u(
    input_path: str,
    output_path: str,
    reorder_by_group: bool = True,
    filter_shopping: bool = True,
    include_4k: bool = False,
    sort_by_tvg_name: bool = True,
    strip_logo: bool = True,
    strip_hd: bool = True,
    strip_tvg_url: bool = True
) -> None:
    """
    解析 input_path，过滤购物和标清频道，保留高清频道并分为 CCTV、卫视、其他，
    移除 tvg-logo、x-tvg-url 与名称中的 HD 字样，在各自分类内按 tvg-name 排序后写入 output_path
    """
    if not os.path.exists(input_path):
        print(f"错误: 输入文件不存在: {input_path}", file=sys.stderr)
        sys.exit(1)

    with open(input_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    header_lines: List[str] = []
    removed_shopping: List[str] = []
    removed_non_hd: List[str] = []
    final_channels: List[Tuple[str, List[str]]] = []

    current_entry: List[str] = []
    has_started_channels = False

    def add_channel_entry(entry_lines: List[str]) -> None:
        if not entry_lines:
            return
        extinf = entry_lines[0]
        comma_idx = extinf.rfind(",")
        title = extinf[comma_idx + 1:].strip() if comma_idx != -1 else extinf

        # 1. 过滤购物频道
        if filter_shopping and is_shopping_channel(extinf):
            removed_shopping.append(title)
            return

        # 2. 只保留高清频道
        if not is_hd_channel(extinf, include_4k=include_4k):
            removed_non_hd.append(title)
            return

        # 3. 分类为 CCTV、卫视、其他
        cat = classify_category(extinf)
        extinf = update_group_title(extinf, cat)

        # 4. 移除 tvg-logo
        if strip_logo:
            extinf = remove_tvg_logo(extinf)

        # 5. 移除频道名称与 tvg-name 中的 HD 字样
        if strip_hd:
            c_idx = extinf.rfind(",")
            if c_idx != -1:
                cur_title = extinf[c_idx + 1:].strip()
                cleaned_title = remove_hd_suffix(cur_title)
                extinf = f"{extinf[:c_idx]},{cleaned_title}"

            m = re.search(r'tvg-name="([^"]*)"', extinf, re.IGNORECASE)
            if m:
                cur_tvg = m.group(1)
                cleaned_tvg = remove_hd_suffix(cur_tvg)
                extinf = re.sub(r'tvg-name="[^"]*"', f'tvg-name="{cleaned_tvg}"', extinf)

        entry_lines[0] = extinf
        final_channels.append((cat, entry_lines))

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.startswith("#EXTINF"):
            has_started_channels = True
            if current_entry:
                add_channel_entry(current_entry)
            current_entry = [stripped]
        elif not has_started_channels:
            header_lines.append(stripped)
        else:
            if current_entry:
                current_entry.append(stripped)

    # 处理最后一个条目
    if current_entry:
        add_channel_entry(current_entry)

    # 分组统计
    grouped_channels: Dict[str, List[List[str]]] = {
        "CCTV": [],
        "卫视": [],
        "其他": []
    }

    for cat, entry_lines in final_channels:
        grouped_channels[cat].append(entry_lines)

    # 对各分类按照 tvg-name 自然排序
    if sort_by_tvg_name:
        for group_name in grouped_channels:
            grouped_channels[group_name].sort(key=natural_sort_key)

    # 输出统计信息
    total_parsed = len(final_channels) + len(removed_shopping) + len(removed_non_hd)
    print(f"解析完成，原始视频源共 {total_parsed} 个:")
    if filter_shopping and removed_shopping:
        print(f"  - 已过滤购物频道: {len(removed_shopping)} 个: {', '.join(removed_shopping)}")
    print(f"  - 已过滤非高清频道: {len(removed_non_hd)} 个")
    features = []
    if strip_logo:
        features.append("移除 tvg-logo")
    if strip_hd:
        features.append("清除名称中 HD 字样")
    if strip_tvg_url:
        features.append("移除首行 x-tvg-url")
    feat_msg = f"（已{'、'.join(features)}）" if features else ""
    print(f"  - 最终保留高清频道: {len(final_channels)} 个 {feat_msg}")
    print(f"      * CCTV: {len(grouped_channels['CCTV'])} 个")
    print(f"      * 卫视: {len(grouped_channels['卫视'])} 个")
    print(f"      * 其他: {len(grouped_channels['其他'])} 个")

    # 写入输出文件
    output_lines: List[str] = []
    if strip_tvg_url or not header_lines:
        output_lines.append('#EXTM3U')
    else:
        output_lines.extend(header_lines)

    if reorder_by_group:
        # 按照 CCTV -> 卫视 -> 其他 顺序输出
        for group_name in ["CCTV", "卫视", "其他"]:
            for entry in grouped_channels[group_name]:
                output_lines.extend(entry)
    else:
        for _, entry in final_channels:
            output_lines.extend(entry)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(output_lines) + "\n")

    print(f"已成功将修改后的内容输出到: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="将 M3U 直播源只保留高清频道，移除 tvg-logo/x-tvg-url/HD字样，分类为 CCTV、卫视、其他并排序"
    )
    parser.add_argument(
        "-i", "--input",
        default="./shtv.m3u",
        help="输入 M3U 文件路径 (默认: ./shtv.m3u)"
    )
    parser.add_argument(
        "-o", "--output",
        default="./shtv.m3u",
        help="输出 M3U 文件路径 (默认: ./shtv.m3u)"
    )
    parser.add_argument(
        "--no-reorder",
        action="store_true",
        help="保持原有分类顺序（默认按 CCTV -> 卫视 -> 其他 聚类排列）"
    )
    parser.add_argument(
        "--no-sort",
        action="store_true",
        help="不对分类内的频道按 tvg-name 排序"
    )
    parser.add_argument(
        "--keep-shopping",
        action="store_true",
        help="保留购物频道（默认会自动过滤删除购物频道）"
    )
    parser.add_argument(
        "--include-4k",
        action="store_true",
        help="将 4K/超高清频道也作为高清频道一同保留（默认不保留 4K）"
    )
    parser.add_argument(
        "--keep-logo",
        action="store_true",
        help="保留 tvg-logo 信息（默认会自动移除）"
    )
    parser.add_argument(
        "--keep-hd",
        action="store_true",
        help="保留频道名称中的 HD 字样（默认会自动清除）"
    )
    parser.add_argument(
        "--keep-tvg-url",
        action="store_true",
        help="保留首行中的 x-tvg-url 参数（默认会自动移除）"
    )

    args = parser.parse_args()
    process_m3u(
        args.input,
        args.output,
        reorder_by_group=not args.no_reorder,
        filter_shopping=not args.keep_shopping,
        include_4k=args.include_4k,
        sort_by_tvg_name=not args.no_sort,
        strip_logo=not args.keep_logo,
        strip_hd=not args.keep_hd,
        strip_tvg_url=not args.keep_tvg_url
    )


if __name__ == "__main__":
    main()
