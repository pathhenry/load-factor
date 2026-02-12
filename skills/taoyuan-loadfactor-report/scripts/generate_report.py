#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import csv
import html
import json
import math
import os
import re
import shutil
import signal
import subprocess
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable


SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
DEFAULT_CLASSIFICATION_FILE = SKILL_DIR / "config" / "classification_overrides.json"

ROOT = Path.cwd()
PDF_PATH = ROOT / "data" / "input.pdf"
WORK_DIR = ROOT / "work"
RAW_TXT_PATH = WORK_DIR / "raw.txt"
FIG_DIR = ROOT / "figures"
OUT_DIR = ROOT / "output"
SOURCE_PDF_LABEL = PDF_PATH.name

NUMBER_RE = re.compile(r"\d{1,3}(?:,\d{3})*(?:\.\d+)?")
PERIOD_RE = re.compile(r"中華民國\s*(\d{2,3})年\s*(\d{1,2})月份")
TABLE36_RE = re.compile(r"表36(?:-(\d+))?")
TABLE36_AIRPORT_RE = re.compile(r"表36-(\d+)\s+(.+?)國際及兩岸定期航線班機載客率")
NON_36_TABLE_RE = re.compile(r"^\s*表(?!36(?:-|\s))\d+")

GROUP_ALL = "all"
GROUP_INTL = "international"
GROUP_CROSS = "cross_strait"

GROUP_LABELS = {
    "總計": GROUP_ALL,
    "國際航線(含港澳)": GROUP_INTL,
    "兩岸航線": GROUP_CROSS,
}

AIRLINE_TYPE_FSC = "全服務/傳統航空"
AIRLINE_TYPE_LCC = "廉價航空"
AIRLINE_TYPE_OTHER = "其他航空"
AIRLINE_TYPE_UNKNOWN = "未分類"

AIRLINE_TYPE: dict[str, str] = {
    # Taiwan
    "中華": AIRLINE_TYPE_FSC,
    "長榮": AIRLINE_TYPE_FSC,
    "星宇": AIRLINE_TYPE_FSC,
    "華信": AIRLINE_TYPE_FSC,
    "立榮": AIRLINE_TYPE_OTHER,
    "台灣虎航": AIRLINE_TYPE_LCC,
    # Japan
    "日本": AIRLINE_TYPE_FSC,
    "全日空": AIRLINE_TYPE_FSC,
    "捷星日本": AIRLINE_TYPE_LCC,
    "樂桃": AIRLINE_TYPE_LCC,
    # Korea
    "大韓": AIRLINE_TYPE_FSC,
    "韓亞": AIRLINE_TYPE_FSC,
    "真航": AIRLINE_TYPE_LCC,
    "德威": AIRLINE_TYPE_LCC,
    "易斯達": AIRLINE_TYPE_LCC,
    "濟州": AIRLINE_TYPE_LCC,
    "釜山": AIRLINE_TYPE_LCC,
    "可依": AIRLINE_TYPE_LCC,
    # HK/MO
    "國泰": AIRLINE_TYPE_FSC,
    "香港": AIRLINE_TYPE_OTHER,
    "香港快運": AIRLINE_TYPE_LCC,
    "澳門": AIRLINE_TYPE_OTHER,
    "大灣區": AIRLINE_TYPE_LCC,
    # Mainland China
    "國航": AIRLINE_TYPE_FSC,
    "南方": AIRLINE_TYPE_FSC,
    "東方": AIRLINE_TYPE_FSC,
    "山東": AIRLINE_TYPE_FSC,
    "廈門": AIRLINE_TYPE_FSC,
    "海南": AIRLINE_TYPE_FSC,
    "深圳": AIRLINE_TYPE_FSC,
    "春秋": AIRLINE_TYPE_LCC,
    "吉祥": AIRLINE_TYPE_FSC,
    "上海": AIRLINE_TYPE_FSC,
    "四川": AIRLINE_TYPE_FSC,
    # SE Asia
    "新加坡": AIRLINE_TYPE_FSC,
    "酷航": AIRLINE_TYPE_LCC,
    "全亞洲": AIRLINE_TYPE_LCC,
    "馬亞洲": AIRLINE_TYPE_LCC,
    "泰亞洲": AIRLINE_TYPE_LCC,
    "菲亞洲": AIRLINE_TYPE_LCC,
    "泰國": AIRLINE_TYPE_FSC,
    "泰獅": AIRLINE_TYPE_LCC,
    "泰越捷": AIRLINE_TYPE_LCC,
    "越南": AIRLINE_TYPE_FSC,
    "越捷": AIRLINE_TYPE_LCC,
    "越竹": AIRLINE_TYPE_FSC,
    "馬來西亞": AIRLINE_TYPE_FSC,
    "馬印": AIRLINE_TYPE_FSC,
    "菲律賓": AIRLINE_TYPE_FSC,
    "宿霧太平洋": AIRLINE_TYPE_LCC,
    "菲律賓皇家": AIRLINE_TYPE_LCC,
    "汶萊皇家": AIRLINE_TYPE_FSC,
    # Long-haul
    "聯合": AIRLINE_TYPE_FSC,
    "達美": AIRLINE_TYPE_FSC,
    "荷蘭皇家": AIRLINE_TYPE_FSC,
    "紐西蘭": AIRLINE_TYPE_FSC,
    "土耳其": AIRLINE_TYPE_FSC,
    "阿聯酋": AIRLINE_TYPE_FSC,
    "阿提哈德": AIRLINE_TYPE_FSC,
}

REGION_EAST_ASIA = "東北亞"
REGION_SE_ASIA = "東南亞"
REGION_CHINA = "中國大陸(兩岸)"
REGION_HKMO = "港澳"
REGION_N_AMERICA = "北美"
REGION_EUROPE = "歐洲"
REGION_MIDDLE_EAST = "中東"
REGION_OCEANIA = "大洋洲"
REGION_PACIFIC = "太平洋島嶼"
REGION_OTHER = "其他"
REGION_UNKNOWN = "未分類"

DEST_REGION: dict[str, str] = {
    # 港澳
    "香港": REGION_HKMO,
    "澳門": REGION_HKMO,
    # 中國大陸
    "上海浦東": REGION_CHINA,
    "上海虹橋": REGION_CHINA,
    "南京": REGION_CHINA,
    "北京": REGION_CHINA,
    "成都天府": REGION_CHINA,
    "廈門": REGION_CHINA,
    "重慶": REGION_CHINA,
    "深圳": REGION_CHINA,
    "廣州": REGION_CHINA,
    "杭州": REGION_CHINA,
    "福州": REGION_CHINA,
    "武漢": REGION_CHINA,
    "寧波": REGION_CHINA,
    "鄭州": REGION_CHINA,
    "青島": REGION_CHINA,
    # 東北亞-日本
    "東京成田": REGION_EAST_ASIA,
    "東京羽田": REGION_EAST_ASIA,
    "大阪": REGION_EAST_ASIA,
    "札幌": REGION_EAST_ASIA,
    "福岡": REGION_EAST_ASIA,
    "名古屋": REGION_EAST_ASIA,
    "沖繩": REGION_EAST_ASIA,
    "仙台": REGION_EAST_ASIA,
    "熊本": REGION_EAST_ASIA,
    "函館": REGION_EAST_ASIA,
    "佐賀": REGION_EAST_ASIA,
    "宮崎": REGION_EAST_ASIA,
    "大分": REGION_EAST_ASIA,
    "岡山": REGION_EAST_ASIA,
    "高松": REGION_EAST_ASIA,
    "松山": REGION_EAST_ASIA,
    "新潟": REGION_EAST_ASIA,
    "小松": REGION_EAST_ASIA,
    "神戶": REGION_EAST_ASIA,
    "廣島": REGION_EAST_ASIA,
    "旭川": REGION_EAST_ASIA,
    "福島": REGION_EAST_ASIA,
    "秋田": REGION_EAST_ASIA,
    "米子": REGION_EAST_ASIA,
    "花卷": REGION_EAST_ASIA,
    "青森": REGION_EAST_ASIA,
    "靜岡": REGION_EAST_ASIA,
    "高知": REGION_EAST_ASIA,
    "鹿兒島": REGION_EAST_ASIA,
    # 東北亞-韓國
    "首爾仁川": REGION_EAST_ASIA,
    "首爾金浦": REGION_EAST_ASIA,
    "釜山": REGION_EAST_ASIA,
    "大邱": REGION_EAST_ASIA,
    "清州": REGION_EAST_ASIA,
    "濟州": REGION_EAST_ASIA,
    # 東南亞
    "新加坡": REGION_SE_ASIA,
    "吉隆坡": REGION_SE_ASIA,
    "檳城": REGION_SE_ASIA,
    "亞庇": REGION_SE_ASIA,
    "曼谷廊曼": REGION_SE_ASIA,
    "曼谷蘇凡納布": REGION_SE_ASIA,
    "清邁": REGION_SE_ASIA,
    "普吉": REGION_SE_ASIA,
    "河內": REGION_SE_ASIA,
    "胡志明市": REGION_SE_ASIA,
    "峴港": REGION_SE_ASIA,
    "芽莊金蘭": REGION_SE_ASIA,
    "蓮姜": REGION_SE_ASIA,
    "富國島": REGION_SE_ASIA,
    "峇里島": REGION_SE_ASIA,
    "雅加達": REGION_SE_ASIA,
    "馬尼拉": REGION_SE_ASIA,
    "宿霧": REGION_SE_ASIA,
    "克拉克": REGION_SE_ASIA,
    "汶萊": REGION_SE_ASIA,
    "金邊": REGION_SE_ASIA,
    # 太平洋島嶼
    "關島": REGION_PACIFIC,
    "帛琉": REGION_PACIFIC,
    "長灘島(卡提克蘭)": REGION_PACIFIC,
    # 大洋洲
    "雪梨": REGION_OCEANIA,
    "墨爾本": REGION_OCEANIA,
    "布里斯本": REGION_OCEANIA,
    "奧克蘭": REGION_OCEANIA,
    # 中東
    "杜拜": REGION_MIDDLE_EAST,
    "阿布達比": REGION_MIDDLE_EAST,
    # 歐洲
    "巴黎": REGION_EUROPE,
    "倫敦希斯洛": REGION_EUROPE,
    "阿姆斯特丹": REGION_EUROPE,
    "維也納": REGION_EUROPE,
    "米蘭": REGION_EUROPE,
    "羅馬": REGION_EUROPE,
    "布拉格": REGION_EUROPE,
    "法蘭克福": REGION_EUROPE,
    "慕尼黑": REGION_EUROPE,
    "伊斯坦堡": REGION_EUROPE,
    # 北美
    "洛杉磯": REGION_N_AMERICA,
    "舊金山": REGION_N_AMERICA,
    "西雅圖": REGION_N_AMERICA,
    "溫哥華": REGION_N_AMERICA,
    "多倫多": REGION_N_AMERICA,
    "芝加哥": REGION_N_AMERICA,
    "紐約": REGION_N_AMERICA,
    "鳳凰城": REGION_N_AMERICA,
    "達拉斯": REGION_N_AMERICA,
    "休士頓": REGION_N_AMERICA,
    "安大略": REGION_N_AMERICA,
}

REGION_COLOR = {
    REGION_EAST_ASIA: "#2563eb",
    REGION_SE_ASIA: "#16a34a",
    REGION_HKMO: "#f97316",
    REGION_CHINA: "#ef4444",
    REGION_N_AMERICA: "#0ea5e9",
    REGION_EUROPE: "#a855f7",
    REGION_MIDDLE_EAST: "#f59e0b",
    REGION_OCEANIA: "#14b8a6",
    REGION_PACIFIC: "#64748b",
    REGION_OTHER: "#64748b",
    REGION_UNKNOWN: "#94a3b8",
}

JAPAN_DESTINATIONS = {
    "東京成田", "東京羽田", "大阪", "札幌", "福岡", "名古屋", "沖繩", "仙台", "熊本",
    "函館", "佐賀", "宮崎", "大分", "岡山", "高松", "松山", "新潟", "小松", "神戶",
    "廣島", "旭川", "福島", "秋田", "米子", "花卷", "青森", "靜岡", "高知", "鹿兒島",
}

KOREA_DESTINATIONS = {"首爾仁川", "首爾金浦", "釜山", "大邱", "清州", "濟州"}

ROUTE_GROUP_ORDER = [
    "日本航線",
    "韓國航線",
    "中國、香港、澳門航線",
    "東南亞航線",
    "美國、加拿大航線",
    "歐洲航線",
    "中東航線",
    "大洋洲/太平洋航線",
    "其他航線",
]

ROUTE_GROUP_BY_DEST: dict[str, str] = {}

# Preserve built-in defaults and allow overrides from classification file.
AIRLINE_TYPE_BASE = dict(AIRLINE_TYPE)
DEST_REGION_BASE = dict(DEST_REGION)


@dataclass(frozen=True)
class Metrics:
    flights_total: int
    seats_total: int
    pax_total: int
    lf_total_reported: float
    flights_in: int
    seats_in: int
    pax_in: int
    lf_in_reported: float
    flights_out: int
    seats_out: int
    pax_out: int
    lf_out_reported: float

    @property
    def lf_total_calc(self) -> float:
        return pct(self.pax_total, self.seats_total)

    @property
    def lf_in_calc(self) -> float:
        return pct(self.pax_in, self.seats_in)

    @property
    def lf_out_calc(self) -> float:
        return pct(self.pax_out, self.seats_out)

    @property
    def seats_per_flight(self) -> float:
        if self.flights_total <= 0:
            return 0.0
        return self.seats_total / self.flights_total

    @property
    def pax_per_flight(self) -> float:
        if self.flights_total <= 0:
            return 0.0
        return self.pax_total / self.flights_total


@dataclass(frozen=True)
class DestinationRow:
    section_key: str
    airport_name: str
    dest: str
    group: str
    metrics: Metrics

    @property
    def region(self) -> str:
        return resolve_destination_region(self.dest, self.group)

    @property
    def haul(self) -> str:
        # Integrate both long/short and medium view.
        if self.region in {REGION_N_AMERICA, REGION_EUROPE, REGION_MIDDLE_EAST, REGION_OCEANIA}:
            return "長程"
        if self.region in {REGION_SE_ASIA, REGION_PACIFIC}:
            return "中程"
        return "短程"


@dataclass(frozen=True)
class AirlineRouteRow:
    section_key: str
    airport_name: str
    rank: int
    airline: str
    airline_type: str
    dest: str
    group: str
    metrics: Metrics

    @property
    def region(self) -> str:
        return resolve_destination_region(self.dest, self.group)

    @property
    def haul(self) -> str:
        if self.region in {REGION_N_AMERICA, REGION_EUROPE, REGION_MIDDLE_EAST, REGION_OCEANIA}:
            return "長程"
        if self.region in {REGION_SE_ASIA, REGION_PACIFIC}:
            return "中程"
        return "短程"


@dataclass
class SectionData:
    section_key: str
    airport_name: str
    destination_rows: list[DestinationRow]
    airline_rows: list[AirlineRouteRow]


def resolve_airline_type(airline: str) -> str:
    return AIRLINE_TYPE.get(airline, AIRLINE_TYPE_UNKNOWN)


def resolve_destination_region(dest: str, group: str) -> str:
    if group == GROUP_CROSS:
        return REGION_CHINA
    if dest in GROUP_LABELS:
        return REGION_OTHER
    return DEST_REGION.get(dest, REGION_UNKNOWN)


def ensure_classification_file(path: Path) -> None:
    if path.exists():
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    template = {
        "airline_type": {},
        "destination_region": {},
        "route_group_by_destination": {},
    }
    path.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _ensure_str_map(parent: dict[str, object], key: str) -> dict[str, str]:
    if key not in parent:
        return {}
    value = parent[key]
    if not isinstance(value, dict):
        raise RuntimeError(f"classification file key '{key}' must be an object")

    out: dict[str, str] = {}
    for k, v in value.items():
        if v in (None, ""):
            continue
        if not isinstance(k, str) or not isinstance(v, str):
            raise RuntimeError(f"classification file key '{key}' must contain string:string pairs")
        out[k.strip()] = v.strip()
    return out


def load_classification_overrides(classification_file: Path) -> None:
    global AIRLINE_TYPE, DEST_REGION, ROUTE_GROUP_BY_DEST

    ensure_classification_file(classification_file)

    try:
        data = json.loads(classification_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"分類檔 JSON 格式錯誤：{classification_file} ({exc})") from exc

    if not isinstance(data, dict):
        raise RuntimeError(f"分類檔內容需為 JSON object：{classification_file}")

    AIRLINE_TYPE = dict(AIRLINE_TYPE_BASE)
    DEST_REGION = dict(DEST_REGION_BASE)
    ROUTE_GROUP_BY_DEST = {}

    airline_overrides = _ensure_str_map(data, "airline_type")
    dest_overrides = _ensure_str_map(data, "destination_region")
    route_group_overrides = _ensure_str_map(data, "route_group_by_destination")

    AIRLINE_TYPE.update(airline_overrides)
    DEST_REGION.update(dest_overrides)
    ROUTE_GROUP_BY_DEST.update(route_group_overrides)


def collect_unknown_classifications(sections: dict[str, "SectionData"]) -> tuple[list[str], list[str]]:
    unknown_airlines = sorted(
        {
            row.airline
            for section in sections.values()
            for row in section.airline_rows
            if resolve_airline_type(row.airline) == AIRLINE_TYPE_UNKNOWN
        }
    )

    unknown_destinations = sorted(
        {
            row.dest
            for section in sections.values()
            for row in section.destination_rows
            if row.dest not in GROUP_LABELS and resolve_destination_region(row.dest, row.group) == REGION_UNKNOWN
        }
    )

    return unknown_airlines, unknown_destinations


def write_unknown_classification_file(
    path: Path,
    unknown_airlines: list[str],
    unknown_destinations: list[str],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "note": "請補齊未知分類，並把對應值填入。可直接更新 skill 的 classification_overrides.json。",
        "allowed_values": {
            "airline_type": [AIRLINE_TYPE_FSC, AIRLINE_TYPE_LCC, AIRLINE_TYPE_OTHER, AIRLINE_TYPE_UNKNOWN],
            "destination_region": [
                REGION_EAST_ASIA,
                REGION_SE_ASIA,
                REGION_CHINA,
                REGION_HKMO,
                REGION_N_AMERICA,
                REGION_EUROPE,
                REGION_MIDDLE_EAST,
                REGION_OCEANIA,
                REGION_PACIFIC,
                REGION_OTHER,
                REGION_UNKNOWN,
            ],
            "route_group_by_destination": ROUTE_GROUP_ORDER,
        },
        "airline_type": {name: None for name in unknown_airlines},
        "destination_region": {name: None for name in unknown_destinations},
        "route_group_by_destination": {name: None for name in unknown_destinations},
    }

    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def enforce_unknown_classification_policy(
    sections: dict[str, "SectionData"],
    period_tag: str,
    unknown_policy: str,
) -> Path | None:
    unknown_airlines, unknown_destinations = collect_unknown_classifications(sections)
    if not unknown_airlines and not unknown_destinations:
        return None

    pending_file = OUT_DIR / f"unknown_classifications_{period_tag}.json"
    write_unknown_classification_file(pending_file, unknown_airlines, unknown_destinations)

    if unknown_policy == "fail":
        airline_msg = ", ".join(unknown_airlines) if unknown_airlines else "無"
        dest_msg = ", ".join(unknown_destinations) if unknown_destinations else "無"
        raise RuntimeError(
            "偵測到未知分類，已停止產生報告。\n"
            f"- 未知航空公司類型: {airline_msg}\n"
            f"- 未知航點區域: {dest_msg}\n"
            f"- 待補檔案: {pending_file}\n"
            f"- 建議更新分類檔: {DEFAULT_CLASSIFICATION_FILE}"
        )

    return pending_file


def pct(numer: int, denom: int) -> float:
    if denom <= 0:
        return 0.0
    return (numer / denom) * 100.0


def parse_int(token: str) -> int:
    return int(token.replace(",", ""))


def parse_float(token: str) -> float:
    return float(token.replace(",", ""))


def parse_metrics(tokens_12: list[str]) -> Metrics:
    if len(tokens_12) != 12:
        raise ValueError(f"expected 12 numeric tokens, got {len(tokens_12)}")
    int_idxs = {0, 1, 2, 4, 5, 6, 8, 9, 10}
    vals: list[int | float] = []
    for idx, tok in enumerate(tokens_12):
        if idx in int_idxs:
            vals.append(parse_int(tok))
        else:
            vals.append(parse_float(tok))

    return Metrics(
        flights_total=int(vals[0]),
        seats_total=int(vals[1]),
        pax_total=int(vals[2]),
        lf_total_reported=float(vals[3]),
        flights_in=int(vals[4]),
        seats_in=int(vals[5]),
        pax_in=int(vals[6]),
        lf_in_reported=float(vals[7]),
        flights_out=int(vals[8]),
        seats_out=int(vals[9]),
        pax_out=int(vals[10]),
        lf_out_reported=float(vals[11]),
    )


def configure_paths(pdf_path: Path, run_dir: Path) -> None:
    global ROOT, PDF_PATH, WORK_DIR, RAW_TXT_PATH, FIG_DIR, OUT_DIR, SOURCE_PDF_LABEL

    ROOT = run_dir.resolve()
    PDF_PATH = pdf_path.resolve()
    WORK_DIR = ROOT / "work"
    RAW_TXT_PATH = WORK_DIR / "raw.txt"
    FIG_DIR = ROOT / "figures"
    OUT_DIR = ROOT / "output"
    SOURCE_PDF_LABEL = PDF_PATH.name


def ensure_raw_text() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    if not PDF_PATH.exists():
        raise FileNotFoundError(PDF_PATH)

    subprocess.run(
        ["pdftotext", "-layout", str(PDF_PATH), str(RAW_TXT_PATH)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def detect_period() -> tuple[str, str, str]:
    if not RAW_TXT_PATH.exists():
        return ("未知月份", "未能自動辨識年月", "unknown")
    text = RAW_TXT_PATH.read_text(encoding="utf-8", errors="replace")
    m = PERIOD_RE.search(text)
    if not m:
        return ("未知月份", "未能自動辨識年月", "unknown")

    roc_year = int(m.group(1))
    month = int(m.group(2))
    ad_year = roc_year + 1911
    period_label = f"{ad_year}年{month}月"
    period_detail = f"中華民國{roc_year}年{month}月份（西元{ad_year}年{month}月）"
    period_tag = f"{ad_year}-{month:02d}"
    return period_label, period_detail, period_tag


def parse_heading(line: str) -> tuple[str, str] | None:
    m = TABLE36_RE.search(line)
    if not m:
        return None

    suffix = m.group(1)
    if suffix:
        section_key = f"36-{suffix}"
        m_air = TABLE36_AIRPORT_RE.search(line)
        if m_air:
            airport_name = m_air.group(2).strip()
        else:
            airport_name = section_key
    else:
        section_key = "36"
        airport_name = "全部機場"

    return section_key, airport_name


def parse_table36_family() -> dict[str, SectionData]:
    ensure_raw_text()

    sections: dict[str, SectionData] = {}

    current_key: str | None = None
    current_group: str | None = None
    current_dest: str | None = None
    seen_36 = False

    with RAW_TXT_PATH.open("r", encoding="utf-8", errors="replace") as f:
        for raw_line in f:
            line = raw_line.replace("\f", "").rstrip("\n")

            if current_key and NON_36_TABLE_RE.match(line):
                break

            heading = parse_heading(line)
            if heading:
                seen_36 = True
                section_key, airport_name = heading

                if section_key not in sections:
                    sections[section_key] = SectionData(
                        section_key=section_key,
                        airport_name=airport_name,
                        destination_rows=[],
                        airline_rows=[],
                    )
                elif sections[section_key].airport_name.startswith("36-") and airport_name != section_key:
                    sections[section_key].airport_name = airport_name

                # For continuation pages of the same section, keep current context.
                if current_key != section_key:
                    current_key = section_key
                    current_group = None
                    current_dest = None
                continue

            if not seen_36 or not current_key:
                continue

            section = sections[current_key]
            matches = list(NUMBER_RE.finditer(line))
            tokens = [m.group(0) for m in matches]

            if len(tokens) == 12:
                name = line[: matches[0].start()].strip() if matches else ""
                if not name:
                    continue

                metrics = parse_metrics(tokens)
                group = current_group or "unknown"

                if name in GROUP_LABELS:
                    group = GROUP_LABELS[name]
                    if group in {GROUP_INTL, GROUP_CROSS}:
                        current_group = group
                    current_dest = None
                else:
                    current_dest = name

                section.destination_rows.append(
                    DestinationRow(
                        section_key=section.section_key,
                        airport_name=section.airport_name,
                        dest=name,
                        group=group,
                        metrics=metrics,
                    )
                )

            elif len(tokens) == 13:
                if not current_dest or len(matches) < 2:
                    continue

                second_start = matches[1].start()
                name_part = line[:second_start].strip()
                m_rank = re.match(r"^(\d+)\s+(.*)$", name_part)
                if not m_rank:
                    continue

                rank = int(m_rank.group(1))
                airline = m_rank.group(2).strip()
                metrics = parse_metrics(tokens[1:])

                section.airline_rows.append(
                    AirlineRouteRow(
                        section_key=section.section_key,
                        airport_name=section.airport_name,
                        rank=rank,
                        airline=airline,
                        airline_type=resolve_airline_type(airline),
                        dest=current_dest,
                        group=current_group or "unknown",
                        metrics=metrics,
                    )
                )

    return sections


def section_sort_key(section_key: str) -> tuple[int, int]:
    if section_key == "36":
        return (0, 0)
    m = re.match(r"36-(\d+)", section_key)
    if not m:
        return (1, 999)
    return (1, int(m.group(1)))


def get_row_by_dest(rows: list[DestinationRow], dest_name: str) -> DestinationRow | None:
    for row in rows:
        if row.dest == dest_name:
            return row
    return None


def real_destinations(rows: list[DestinationRow]) -> list[DestinationRow]:
    return [row for row in rows if row.dest not in GROUP_LABELS]


def aggregate_airlines(rows: list[AirlineRouteRow]) -> list[dict[str, object]]:
    agg: dict[str, dict[str, object]] = {}
    for row in rows:
        item = agg.setdefault(
            row.airline,
            dict(
                airline=row.airline,
                airline_type=row.airline_type,
                flights=0,
                seats=0,
                pax=0,
                flights_in=0,
                seats_in=0,
                pax_in=0,
                flights_out=0,
                seats_out=0,
                pax_out=0,
                dests=set(),
            ),
        )

        metrics = row.metrics
        item["flights"] += metrics.flights_total
        item["seats"] += metrics.seats_total
        item["pax"] += metrics.pax_total
        item["flights_in"] += metrics.flights_in
        item["seats_in"] += metrics.seats_in
        item["pax_in"] += metrics.pax_in
        item["flights_out"] += metrics.flights_out
        item["seats_out"] += metrics.seats_out
        item["pax_out"] += metrics.pax_out
        item["dests"].add(row.dest)

    out = []
    for item in agg.values():
        seats = int(item["seats"])
        pax = int(item["pax"])
        out.append(
            dict(
                airline=item["airline"],
                airline_type=item["airline_type"],
                flights=int(item["flights"]),
                seats=seats,
                pax=pax,
                lf=pct(pax, seats),
                seats_per_flight=(seats / item["flights"]) if item["flights"] else 0.0,
                dest_count=len(item["dests"]),
                pax_in=int(item["pax_in"]),
                pax_out=int(item["pax_out"]),
                lf_in=pct(int(item["pax_in"]), int(item["seats_in"])),
                lf_out=pct(int(item["pax_out"]), int(item["seats_out"])),
            )
        )

    out.sort(key=lambda r: r["pax"], reverse=True)
    return out


def aggregate_simple(rows: list[AirlineRouteRow], key_fn) -> list[dict[str, object]]:
    agg: dict[str, dict[str, object]] = {}

    for row in rows:
        key = key_fn(row)
        item = agg.setdefault(key, dict(key=key, flights=0, seats=0, pax=0))
        metrics = row.metrics
        item["flights"] += metrics.flights_total
        item["seats"] += metrics.seats_total
        item["pax"] += metrics.pax_total

    out = []
    for item in agg.values():
        seats = int(item["seats"])
        pax = int(item["pax"])
        out.append(
            dict(
                key=item["key"],
                flights=int(item["flights"]),
                seats=seats,
                pax=pax,
                lf=pct(pax, seats),
            )
        )

    out.sort(key=lambda r: r["seats"], reverse=True)
    return out


def compute_hhi(rows: list[AirlineRouteRow]) -> list[dict[str, object]]:
    by_dest: dict[str, list[AirlineRouteRow]] = {}
    for row in rows:
        by_dest.setdefault(row.dest, []).append(row)

    out = []
    for dest, items in by_dest.items():
        seats_total = sum(item.metrics.seats_total for item in items)
        if seats_total <= 0:
            continue
        shares = [(item.metrics.seats_total / seats_total) for item in items]
        hhi = sum(s * s for s in shares) * 10000.0
        top3 = sorted(((item.airline, item.metrics.seats_total) for item in items), key=lambda x: x[1], reverse=True)[:3]
        out.append(
            dict(
                dest=dest,
                seats=seats_total,
                airlines=len(items),
                hhi=hhi,
                top3=", ".join(f"{air}({fmt_int(seats)})" for air, seats in top3),
            )
        )

    out.sort(key=lambda r: r["hhi"])
    return out


def fmt_int(n: int) -> str:
    return f"{n:,}"


def fmt_pct(x: float) -> str:
    return f"{x:.1f}%"


def fmt_float(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}f}"


def svg_escape(text: str) -> str:
    return html.escape(text, quote=True)


def svg_header(width: int, height: int, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{svg_escape(title)}">'
        "<style>"
        "text{font-family:-apple-system,BlinkMacSystemFont,'PingFang TC','Noto Sans TC','Microsoft JhengHei',sans-serif;}"
        ".t{font-size:16px;font-weight:700;fill:#0f172a;}"
        ".s{font-size:12px;fill:#334155;}"
        ".axis{stroke:#cbd5e1;stroke-width:1;}"
        ".grid{stroke:#e2e8f0;stroke-width:1;}"
        "</style>"
    )


def svg_footer() -> str:
    return "</svg>"


def svg_hbar(
    items: list[tuple[str, float]],
    title: str,
    value_fmt,
    *,
    width: int = 980,
    bar_color: str = "#2563eb",
    max_value: float | None = None,
    x_label: str | None = None,
    unit_note: str | None = None,
) -> str:
    margin_top = 56
    margin_left = 250
    margin_right = 110
    margin_bottom = 36
    bar_h = 16
    gap = 8

    n = max(1, len(items))
    height = margin_top + margin_bottom + n * (bar_h + gap) + 6

    values = [v for _, v in items] or [0.0]
    vmax = max_value if max_value is not None else max(values) * 1.05
    if vmax <= 0:
        vmax = 1.0

    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom

    ticks = 5
    tick_vals = [vmax * i / ticks for i in range(ticks + 1)]

    out = [svg_header(width, height, title)]
    out.append(f'<text class="t" x="20" y="32">{svg_escape(title)}</text>')
    if unit_note:
        out.append(f'<text class="s" x="20" y="50">{svg_escape(unit_note)}</text>')

    y0 = margin_top
    x0 = margin_left

    for tick_value in tick_vals:
        x = x0 + (tick_value / vmax) * plot_w
        out.append(f'<line class="grid" x1="{x:.2f}" y1="{y0}" x2="{x:.2f}" y2="{y0 + plot_h}"/>')
        out.append(
            f'<text class="s" x="{x:.2f}" y="{y0 + plot_h + 18}" text-anchor="middle">{svg_escape(value_fmt(tick_value))}</text>'
        )

    out.append(f'<line class="axis" x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0 + plot_h}"/>')
    out.append(f'<line class="axis" x1="{x0}" y1="{y0 + plot_h}" x2="{x0 + plot_w}" y2="{y0 + plot_h}"/>')

    if x_label:
        out.append(f'<text class="s" x="{x0 + plot_w/2:.2f}" y="{height - 8}" text-anchor="middle">{svg_escape(x_label)}</text>')

    for idx, (label, value) in enumerate(items):
        y = margin_top + idx * (bar_h + gap)
        bar_w = (value / vmax) * plot_w
        out.append(f'<text class="s" x="{margin_left - 10}" y="{y + bar_h - 2}" text-anchor="end">{svg_escape(label)}</text>')
        out.append(f'<rect x="{x0:.2f}" y="{y:.2f}" width="{bar_w:.2f}" height="{bar_h}" rx="3" fill="{bar_color}"/>')
        out.append(f'<text class="s" x="{x0 + bar_w + 6:.2f}" y="{y + bar_h - 2}">{svg_escape(value_fmt(value))}</text>')

    out.append(svg_footer())
    return "".join(out)


def svg_scatter(
    rows: list[DestinationRow],
    title: str,
    *,
    width: int = 980,
    height: int = 560,
) -> str:
    margin = dict(top=56, left=70, right=220, bottom=54)
    plot_w = width - margin["left"] - margin["right"]
    plot_h = height - margin["top"] - margin["bottom"]

    points = []
    for row in rows:
        seats = row.metrics.seats_total
        if seats <= 0:
            continue
        points.append((math.log10(seats), row.metrics.lf_total_calc, row))

    if not points:
        return svg_hbar([], title, lambda _: "", width=width)

    x_vals = [p[0] for p in points]
    y_vals = [p[1] for p in points]
    x_min, x_max = min(x_vals), max(x_vals)
    y_min, y_max = 40.0, min(100.0, max(max(y_vals) + 2.0, 70.0))
    if x_max - x_min < 1e-6:
        x_max = x_min + 1.0

    def x_px(x: float) -> float:
        return margin["left"] + (x - x_min) / (x_max - x_min) * plot_w

    def y_px(y: float) -> float:
        return margin["top"] + (1.0 - (y - y_min) / (y_max - y_min)) * plot_h

    out = [svg_header(width, height, title)]
    out.append(f'<text class="t" x="20" y="32">{svg_escape(title)}</text>')
    out.append('<text class="s" x="20" y="50">X軸：座位數(對數); Y軸：載客率(重算)</text>')

    for frac in [0, 0.25, 0.5, 0.75, 1.0]:
        y = margin["top"] + frac * plot_h
        out.append(f'<line class="grid" x1="{margin["left"]}" y1="{y:.2f}" x2="{margin["left"] + plot_w}" y2="{y:.2f}"/>')

    for tick_value in [y_min, (y_min + y_max) / 2, y_max]:
        y = y_px(tick_value)
        out.append(f'<text class="s" x="{margin["left"]-10}" y="{y+4:.2f}" text-anchor="end">{svg_escape(fmt_pct(tick_value))}</text>')

    for seats in [2000, 5000, 10000, 20000, 50000, 100000, 200000, 400000]:
        lx = math.log10(seats)
        if lx < x_min or lx > x_max:
            continue
        x = x_px(lx)
        out.append(f'<line class="grid" x1="{x:.2f}" y1="{margin["top"]}" x2="{x:.2f}" y2="{margin["top"]+plot_h}"/>')
        out.append(f'<text class="s" x="{x:.2f}" y="{margin["top"]+plot_h+22}" text-anchor="middle">{fmt_int(seats)}</text>')

    out.append(f'<line class="axis" x1="{margin["left"]}" y1="{margin["top"]}" x2="{margin["left"]}" y2="{margin["top"] + plot_h}"/>')
    out.append(f'<line class="axis" x1="{margin["left"]}" y1="{margin["top"] + plot_h}" x2="{margin["left"] + plot_w}" y2="{margin["top"] + plot_h}"/>')

    for x, lf, row in points:
        cx, cy = x_px(x), y_px(lf)
        radius = max(2.5, min(10.0, math.sqrt(row.metrics.seats_total) / 180.0))
        color = REGION_COLOR.get(row.region, REGION_COLOR[REGION_UNKNOWN])
        out.append(
            f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{radius:.2f}" fill="{color}" opacity="0.75">'
            f'<title>{svg_escape(row.dest)}\n座位 {fmt_int(row.metrics.seats_total)}\n載客率 {fmt_pct(row.metrics.lf_total_calc)}</title>'
            '</circle>'
        )

    legend_x = margin["left"] + plot_w + 24
    legend_y = margin["top"] + 10
    out.append(f'<text class="s" x="{legend_x}" y="{legend_y - 6}">區域</text>')

    y_pos = legend_y
    for region in [
        REGION_EAST_ASIA,
        REGION_HKMO,
        REGION_CHINA,
        REGION_SE_ASIA,
        REGION_PACIFIC,
        REGION_OCEANIA,
        REGION_MIDDLE_EAST,
        REGION_EUROPE,
        REGION_N_AMERICA,
        REGION_UNKNOWN,
    ]:
        out.append(f'<rect x="{legend_x}" y="{y_pos:.2f}" width="12" height="12" rx="2" fill="{REGION_COLOR.get(region, "#94a3b8")}"/>')
        out.append(f'<text class="s" x="{legend_x + 18}" y="{y_pos + 11:.2f}">{svg_escape(region)}</text>')
        y_pos += 18

    out.append(svg_footer())
    return "".join(out)


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def write_csv_destinations(rows: list[DestinationRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "section_key",
                "airport_name",
                "dest",
                "group",
                "region",
                "haul",
                "flights_total",
                "seats_total",
                "pax_total",
                "lf_total_reported",
                "lf_total_calc",
                "flights_in",
                "seats_in",
                "pax_in",
                "lf_in_reported",
                "lf_in_calc",
                "flights_out",
                "seats_out",
                "pax_out",
                "lf_out_reported",
                "lf_out_calc",
                "seats_per_flight",
                "pax_per_flight",
            ]
        )

        for row in rows:
            metrics = row.metrics
            writer.writerow(
                [
                    row.section_key,
                    row.airport_name,
                    row.dest,
                    row.group,
                    row.region,
                    row.haul,
                    metrics.flights_total,
                    metrics.seats_total,
                    metrics.pax_total,
                    metrics.lf_total_reported,
                    round(metrics.lf_total_calc, 4),
                    metrics.flights_in,
                    metrics.seats_in,
                    metrics.pax_in,
                    metrics.lf_in_reported,
                    round(metrics.lf_in_calc, 4),
                    metrics.flights_out,
                    metrics.seats_out,
                    metrics.pax_out,
                    metrics.lf_out_reported,
                    round(metrics.lf_out_calc, 4),
                    round(metrics.seats_per_flight, 4),
                    round(metrics.pax_per_flight, 4),
                ]
            )


def write_csv_airline_rows(rows: list[AirlineRouteRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "section_key",
                "airport_name",
                "rank",
                "airline",
                "airline_type",
                "dest",
                "group",
                "region",
                "haul",
                "flights_total",
                "seats_total",
                "pax_total",
                "lf_total_reported",
                "lf_total_calc",
                "flights_in",
                "seats_in",
                "pax_in",
                "lf_in_reported",
                "lf_in_calc",
                "flights_out",
                "seats_out",
                "pax_out",
                "lf_out_reported",
                "lf_out_calc",
                "seats_per_flight",
                "pax_per_flight",
            ]
        )

        for row in rows:
            metrics = row.metrics
            writer.writerow(
                [
                    row.section_key,
                    row.airport_name,
                    row.rank,
                    row.airline,
                    row.airline_type,
                    row.dest,
                    row.group,
                    row.region,
                    row.haul,
                    metrics.flights_total,
                    metrics.seats_total,
                    metrics.pax_total,
                    metrics.lf_total_reported,
                    round(metrics.lf_total_calc, 4),
                    metrics.flights_in,
                    metrics.seats_in,
                    metrics.pax_in,
                    metrics.lf_in_reported,
                    round(metrics.lf_in_calc, 4),
                    metrics.flights_out,
                    metrics.seats_out,
                    metrics.pax_out,
                    metrics.lf_out_reported,
                    round(metrics.lf_out_calc, 4),
                    round(metrics.seats_per_flight, 4),
                    round(metrics.pax_per_flight, 4),
                ]
            )


def _is_numeric_header(header: str) -> bool:
    keys = ("率", "HHI", "座位", "載客", "架次", "比重", "航點數", "航班", "每班", "差")
    return any(key in header for key in keys)


def html_table(
    headers: list[str],
    rows: list[list[str]],
    *,
    table_class: str = "",
    sortable: bool = True,
) -> str:
    classes = ["data-table"]
    if sortable:
        classes.append("sortable")
    if table_class:
        classes.append(table_class)
    class_attr = " ".join(classes)

    th_cells = []
    for header in headers:
        sort_type = "num" if _is_numeric_header(header) else "text"
        th_cells.append(
            f'<th data-sort="{sort_type}"><button type="button" class="sort-btn">{html.escape(header)}</button></th>'
        )
    head_html = "".join(th_cells)
    body = []
    for row in rows:
        body.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>")
    return f'<table class="{class_attr}"><thead><tr>{head_html}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def _airport_short_label(name: str) -> str:
    return name.replace("臺灣", "").replace("國際機場", "").replace("機場", "")


def route_group_label(dest: str, region: str) -> str:
    if dest in ROUTE_GROUP_BY_DEST:
        return ROUTE_GROUP_BY_DEST[dest]
    if dest in JAPAN_DESTINATIONS:
        return "日本航線"
    if dest in KOREA_DESTINATIONS:
        return "韓國航線"
    if region in {REGION_CHINA, REGION_HKMO}:
        return "中國、香港、澳門航線"
    if region == REGION_SE_ASIA:
        return "東南亞航線"
    if region == REGION_N_AMERICA:
        return "美國、加拿大航線"
    if region == REGION_EUROPE:
        return "歐洲航線"
    if region == REGION_MIDDLE_EAST:
        return "中東航線"
    if region in {REGION_OCEANIA, REGION_PACIFIC}:
        return "大洋洲/太平洋航線"
    return "其他航線"


def route_group_sort_key(group_label: str) -> int:
    try:
        return ROUTE_GROUP_ORDER.index(group_label)
    except ValueError:
        return len(ROUTE_GROUP_ORDER)


def render_grouped_route_airline_tables(section: SectionData) -> tuple[str, list[dict[str, object]]]:
    destination_rows = real_destinations(section.destination_rows)
    airline_by_dest: dict[str, list[AirlineRouteRow]] = defaultdict(list)
    for row in section.airline_rows:
        airline_by_dest[row.dest].append(row)

    grouped: dict[str, list[tuple[DestinationRow, list[AirlineRouteRow]]]] = defaultdict(list)
    for dest_row in destination_rows:
        grouped[route_group_label(dest_row.dest, dest_row.region)].append(
            (dest_row, sorted(airline_by_dest.get(dest_row.dest, []), key=lambda item: item.metrics.pax_total, reverse=True))
        )

    csv_records: list[dict[str, object]] = []
    html_blocks: list[str] = []

    for group_name in sorted(grouped.keys(), key=route_group_sort_key):
        items = sorted(grouped[group_name], key=lambda pair: pair[0].metrics.pax_total, reverse=True)
        table_rows: list[list[str]] = []

        for dest_row, airline_rows in items:
            metrics = dest_row.metrics
            table_rows.append(
                [
                    html.escape(dest_row.dest),
                    "<b>合計</b>",
                    fmt_int(metrics.flights_total),
                    fmt_int(metrics.seats_total),
                    fmt_int(metrics.pax_total),
                    fmt_pct(metrics.lf_total_calc),
                    fmt_pct(metrics.lf_in_calc),
                    fmt_pct(metrics.lf_out_calc),
                ]
            )
            csv_records.append(
                dict(
                    section_key=section.section_key,
                    airport_name=section.airport_name,
                    route_group=group_name,
                    region=dest_row.region,
                    destination=dest_row.dest,
                    airline="合計",
                    airline_type="合計",
                    flights_total=metrics.flights_total,
                    seats_total=metrics.seats_total,
                    pax_total=metrics.pax_total,
                    lf_total_calc=round(metrics.lf_total_calc, 4),
                    lf_in_calc=round(metrics.lf_in_calc, 4),
                    lf_out_calc=round(metrics.lf_out_calc, 4),
                )
            )

            for airline_row in airline_rows:
                airline_metrics = airline_row.metrics
                table_rows.append(
                    [
                        html.escape(dest_row.dest),
                        html.escape(airline_row.airline),
                        fmt_int(airline_metrics.flights_total),
                        fmt_int(airline_metrics.seats_total),
                        fmt_int(airline_metrics.pax_total),
                        fmt_pct(airline_metrics.lf_total_calc),
                        fmt_pct(airline_metrics.lf_in_calc),
                        fmt_pct(airline_metrics.lf_out_calc),
                    ]
                )
                csv_records.append(
                    dict(
                        section_key=section.section_key,
                        airport_name=section.airport_name,
                        route_group=group_name,
                        region=airline_row.region,
                        destination=airline_row.dest,
                        airline=airline_row.airline,
                        airline_type=airline_row.airline_type,
                        flights_total=airline_metrics.flights_total,
                        seats_total=airline_metrics.seats_total,
                        pax_total=airline_metrics.pax_total,
                        lf_total_calc=round(airline_metrics.lf_total_calc, 4),
                        lf_in_calc=round(airline_metrics.lf_in_calc, 4),
                        lf_out_calc=round(airline_metrics.lf_out_calc, 4),
                    )
                )

        html_blocks.append(
            "".join(
                [
                    f"<h4>{html.escape(group_name)}</h4>",
                    html_table(
                        [
                            "航點",
                            "航空公司",
                            "飛行架次(次)",
                            "座位總數(位)",
                            "載客人數(人)",
                            "總載客率(%)",
                            "入境載客率(%)",
                            "出境載客率(%)",
                        ],
                        table_rows,
                    ),
                ]
            )
        )

    return "".join(html_blocks), csv_records


def build_html_report(
    period_label: str,
    period_detail: str,
    sections: dict[str, SectionData],
    nationwide: SectionData,
    airport_sections: list[SectionData],
    report_title: str,
    period_tag: str,
) -> Path:
    all_dest = real_destinations(nationwide.destination_rows)
    all_dest.sort(key=lambda row: row.metrics.pax_total, reverse=True)

    all_airline_agg = aggregate_airlines(nationwide.airline_rows)
    by_type = aggregate_simple(nationwide.airline_rows, key_fn=lambda row: row.airline_type)
    by_region = aggregate_simple(nationwide.airline_rows, key_fn=lambda row: row.region)
    by_haul = aggregate_simple(nationwide.airline_rows, key_fn=lambda row: row.haul)
    hhi = compute_hhi(nationwide.airline_rows)

    national_total = get_row_by_dest(nationwide.destination_rows, "總計")
    national_intl = get_row_by_dest(nationwide.destination_rows, "國際航線(含港澳)")
    national_cross = get_row_by_dest(nationwide.destination_rows, "兩岸航線")

    if not national_total:
        raise RuntimeError("未在表36找到「總計」列，無法生成全機場總數據")

    # Airport totals (individual airport sections)
    airport_total_rows = []
    for section in airport_sections:
        total_row = get_row_by_dest(section.destination_rows, "總計")
        if total_row:
            airport_total_rows.append(total_row)
    airport_total_rows.sort(key=lambda row: row.metrics.pax_total, reverse=True)

    # Charts - nationwide (full data, no truncation)
    chart_dest_all = FIG_DIR / "nationwide_all_destinations_by_pax.svg"
    write_text(
        chart_dest_all,
        svg_hbar(
            [(row.dest, float(row.metrics.pax_total)) for row in all_dest],
            "全機場全部航點：載客人數",
            lambda value: fmt_int(int(round(value))),
            bar_color="#0ea5e9",
            x_label="載客人數(人)",
            unit_note="資料源：表36 全機場合計，僅採航點匯總列。",
        ),
    )

    all_dest_by_lf = sorted(all_dest, key=lambda row: row.metrics.lf_total_calc, reverse=True)
    chart_lf_all = FIG_DIR / "nationwide_all_destinations_by_lf.svg"
    write_text(
        chart_lf_all,
        svg_hbar(
            [(row.dest, row.metrics.lf_total_calc) for row in all_dest_by_lf],
            "全機場全部航點：載客率",
            lambda value: fmt_pct(value),
            bar_color="#16a34a",
            max_value=100.0,
            x_label="載客率(%)",
            unit_note="按載客率高到低呈現全部航點。",
        ),
    )

    chart_airline_all = FIG_DIR / "nationwide_all_airlines_by_pax.svg"
    write_text(
        chart_airline_all,
        svg_hbar(
            [(item["airline"], float(item["pax"])) for item in all_airline_agg],
            "全機場全部航空公司：載客人數",
            lambda value: fmt_int(int(round(value))),
            bar_color="#2563eb",
            x_label="載客人數(人)",
            unit_note="資料源：表36 全機場航點x航空公司明細。",
        ),
    )

    chart_airport_pax = FIG_DIR / "airports_by_pax.svg"
    write_text(
        chart_airport_pax,
        svg_hbar(
            [(_airport_short_label(row.airport_name), float(row.metrics.pax_total)) for row in airport_total_rows],
            "各機場載客人數比較",
            lambda value: fmt_int(int(round(value))),
            bar_color="#0f766e",
            x_label="載客人數(人)",
            unit_note="資料源：各表36-x之「總計」列。",
        ),
    )

    chart_airport_lf = FIG_DIR / "airports_by_loadfactor.svg"
    write_text(
        chart_airport_lf,
        svg_hbar(
            [(_airport_short_label(row.airport_name), row.metrics.lf_total_calc) for row in airport_total_rows],
            "各機場載客率比較",
            lambda value: fmt_pct(value),
            bar_color="#7c3aed",
            max_value=100.0,
            x_label="載客率(%)",
            unit_note="資料源：各表36-x之「總計」列；以座位加權重算。",
        ),
    )

    chart_region = FIG_DIR / "nationwide_regions_by_seats.svg"
    write_text(
        chart_region,
        svg_hbar(
            [(item["key"], float(item["seats"])) for item in by_region],
            "全機場：區域運能(座位)規模",
            lambda value: fmt_int(int(round(value))),
            bar_color="#64748b",
            x_label="座位數(位)",
            unit_note="區域為航點分類；兩岸航線歸類中國大陸(兩岸)。",
        ),
    )

    chart_hhi = FIG_DIR / "nationwide_routes_hhi_all.svg"
    write_text(
        chart_hhi,
        svg_hbar(
            [(item["dest"], float(item["hhi"])) for item in hhi],
            "全機場：全部航點市場集中度(HHI)",
            lambda value: fmt_float(value, 0),
            bar_color="#f59e0b",
            x_label="HHI(0-10,000，越高越集中)",
            unit_note="HHI 由低到高排序（0-10,000）。",
        ),
    )

    chart_scatter = FIG_DIR / "nationwide_destinations_scatter.svg"
    write_text(chart_scatter, svg_scatter(all_dest, "全機場航點散佈：座位數 vs 載客率"))

    # Per-airport charts and full tables
    per_airport_blocks = []
    for section in airport_sections:
        total_row = get_row_by_dest(section.destination_rows, "總計")
        if not total_row:
            continue

        airport_dest = real_destinations(section.destination_rows)
        airport_dest.sort(key=lambda row: row.metrics.pax_total, reverse=True)
        airport_airlines = aggregate_airlines(section.airline_rows)

        all_dest_chart = FIG_DIR / f"{section.section_key}_all_destinations.svg"
        all_airline_chart = FIG_DIR / f"{section.section_key}_all_airlines.svg"
        all_dest_lf_chart = FIG_DIR / f"{section.section_key}_all_destinations_lf.svg"

        write_text(
            all_dest_chart,
            svg_hbar(
                [(row.dest, float(row.metrics.pax_total)) for row in airport_dest],
                f"{section.airport_name} 全部航點：載客人數",
                lambda value: fmt_int(int(round(value))),
                bar_color="#0284c7",
                x_label="載客人數(人)",
            ),
        )

        write_text(
            all_airline_chart,
            svg_hbar(
                [(item["airline"], float(item["pax"])) for item in airport_airlines],
                f"{section.airport_name} 全部航空公司：載客人數",
                lambda value: fmt_int(int(round(value))),
                bar_color="#1d4ed8",
                x_label="載客人數(人)",
            ),
        )
        write_text(
            all_dest_lf_chart,
            svg_hbar(
                [(row.dest, row.metrics.lf_total_calc) for row in sorted(airport_dest, key=lambda r: r.metrics.lf_total_calc, reverse=True)],
                f"{section.airport_name} 全部航點：載客率",
                lambda value: fmt_pct(value),
                bar_color="#059669",
                max_value=100.0,
                x_label="載客率(%)",
            ),
        )

        gap = []
        for row in airport_dest:
            diff = row.metrics.lf_in_calc - row.metrics.lf_out_calc
            gap.append((abs(diff), diff, row))
        gap.sort(key=lambda item: item[0], reverse=True)

        route_tables_html, _ = render_grouped_route_airline_tables(section)

        per_airport_blocks.append(
            dict(
                section=section,
                total=total_row,
                intl=get_row_by_dest(section.destination_rows, "國際航線(含港澳)"),
                cross=get_row_by_dest(section.destination_rows, "兩岸航線"),
                all_dest=airport_dest,
                all_airline=airport_airlines,
                gap=gap,
                chart_dest=all_dest_chart,
                chart_dest_lf=all_dest_lf_chart,
                chart_airline=all_airline_chart,
                grouped_route_tables_html=route_tables_html,
            )
        )

    period_now = datetime.now().strftime("%Y-%m-%d %H:%M")

    def img_figure(path: Path, caption: str) -> str:
        relative = os.path.relpath(path, OUT_DIR)
        return f'<figure><img src="{html.escape(relative)}" alt="{html.escape(caption)}"><figcaption>{html.escape(caption)}</figcaption></figure>'

    summary_table = html_table(
        ["指標", "合計", "入境", "出境"],
        [
            ["飛行架次(次)", fmt_int(national_total.metrics.flights_total), fmt_int(national_total.metrics.flights_in), fmt_int(national_total.metrics.flights_out)],
            ["座位總數(位)", fmt_int(national_total.metrics.seats_total), fmt_int(national_total.metrics.seats_in), fmt_int(national_total.metrics.seats_out)],
            ["載客人數(人)", fmt_int(national_total.metrics.pax_total), fmt_int(national_total.metrics.pax_in), fmt_int(national_total.metrics.pax_out)],
            ["載客率(%)", fmt_pct(national_total.metrics.lf_total_calc), fmt_pct(national_total.metrics.lf_in_calc), fmt_pct(national_total.metrics.lf_out_calc)],
        ],
    )

    airport_table_rows = []
    for row in airport_total_rows:
        airport_table_rows.append(
            [
                html.escape(row.airport_name),
                fmt_int(row.metrics.flights_total),
                fmt_int(row.metrics.seats_total),
                fmt_int(row.metrics.pax_total),
                fmt_pct(row.metrics.lf_total_calc),
                fmt_pct(pct(row.metrics.pax_total, national_total.metrics.pax_total)),
            ]
        )

    airport_totals_table = html_table(
        ["機場", "飛行架次", "座位", "載客", "載客率", "載客占全機場比重"],
        airport_table_rows,
    )

    top_dest_table = html_table(
        ["航點", "座位", "載客", "載客率", "每班座位", "每班載客"],
        [
            [
                html.escape(row.dest),
                fmt_int(row.metrics.seats_total),
                fmt_int(row.metrics.pax_total),
                fmt_pct(row.metrics.lf_total_calc),
                fmt_float(row.metrics.seats_per_flight, 1),
                fmt_float(row.metrics.pax_per_flight, 1),
            ]
            for row in all_dest
        ],
    )

    top_airline_table = html_table(
        ["航空公司", "類型", "座位", "載客", "載客率", "航點數"],
        [
            [
                html.escape(item["airline"]),
                html.escape(item["airline_type"]),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["pax"])),
                fmt_pct(float(item["lf"])),
                fmt_int(int(item["dest_count"])),
            ]
            for item in all_airline_agg
        ],
    )

    mix_table = html_table(
        ["航空公司類型", "航班", "座位", "載客", "載客率"],
        [
            [
                html.escape(item["key"]),
                fmt_int(int(item["flights"])),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["pax"])),
                fmt_pct(float(item["lf"])),
            ]
            for item in by_type
        ],
    )

    region_table = html_table(
        ["區域", "航班", "座位", "載客", "載客率"],
        [
            [
                html.escape(item["key"]),
                fmt_int(int(item["flights"])),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["pax"])),
                fmt_pct(float(item["lf"])),
            ]
            for item in by_region
        ],
    )

    haul_table = html_table(
        ["航程", "航班", "座位", "載客", "載客率"],
        [
            [
                html.escape(item["key"]),
                fmt_int(int(item["flights"])),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["pax"])),
                fmt_pct(float(item["lf"])),
            ]
            for item in by_haul
        ],
    )

    hhi_table = html_table(
        ["航點", "座位", "航空公司數", "HHI", "前三大航空公司(座位)"],
        [
            [
                html.escape(item["dest"]),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["airlines"])),
                fmt_float(float(item["hhi"]), 0),
                html.escape(item["top3"]),
            ]
            for item in hhi
        ],
    )

    airport_detail_html = []
    for block in per_airport_blocks:
        section = block["section"]
        total = block["total"]
        intl = block["intl"]
        cross = block["cross"]

        section_table_rows = [
            ["總計", fmt_int(total.metrics.flights_total), fmt_int(total.metrics.seats_total), fmt_int(total.metrics.pax_total), fmt_pct(total.metrics.lf_total_calc)]
        ]
        if intl:
            section_table_rows.append(
                ["國際航線(含港澳)", fmt_int(intl.metrics.flights_total), fmt_int(intl.metrics.seats_total), fmt_int(intl.metrics.pax_total), fmt_pct(intl.metrics.lf_total_calc)]
            )
        if cross:
            section_table_rows.append(
                ["兩岸航線", fmt_int(cross.metrics.flights_total), fmt_int(cross.metrics.seats_total), fmt_int(cross.metrics.pax_total), fmt_pct(cross.metrics.lf_total_calc)]
            )

        all_dest_rows = [
            [
                html.escape(row.dest),
                fmt_int(row.metrics.seats_total),
                fmt_int(row.metrics.pax_total),
                fmt_pct(row.metrics.lf_total_calc),
            ]
            for row in block["all_dest"]
        ]

        all_airline_rows = [
            [
                html.escape(item["airline"]),
                html.escape(item["airline_type"]),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["pax"])),
                fmt_pct(float(item["lf"])),
            ]
            for item in block["all_airline"]
        ]

        gap_rows = [
            [
                html.escape(row.dest),
                fmt_pct(row.metrics.lf_in_calc),
                fmt_pct(row.metrics.lf_out_calc),
                f"{diff:+.1f}%",
                fmt_int(row.metrics.seats_total),
            ]
            for _, diff, row in block["gap"]
        ]

        airport_detail_html.append(
            "".join(
                [
                    f"<section class=\"airport\"><h3>{html.escape(section.airport_name)}（{html.escape(section.section_key)}）</h3>",
                    html_table(["分類", "飛行架次", "座位", "載客", "載客率"], section_table_rows),
                    "<div class=\"grid2\">",
                    "<div>",
                    "<h4>全部航點</h4>",
                    html_table(["航點", "座位", "載客", "載客率"], all_dest_rows),
                    img_figure(block["chart_dest"], f"{section.airport_name} 全部航點：載客人數"),
                    img_figure(block["chart_dest_lf"], f"{section.airport_name} 全部航點：載客率"),
                    "</div>",
                    "<div>",
                    "<h4>全部航空公司</h4>",
                    html_table(["航空公司", "類型", "座位", "載客", "載客率"], all_airline_rows),
                    img_figure(block["chart_airline"], f"{section.airport_name} 全部航空公司：載客人數"),
                    "</div>",
                    "</div>",
                    "<h4>入境/出境差異（全部航點）</h4>",
                    html_table(["航點", "入境載客率", "出境載客率", "差(入-出)", "座位"], gap_rows),
                    "<h4>分航點、分公司完整明細（全部）</h4>",
                    block["grouped_route_tables_html"],
                    "</section>",
                ]
            )
        )

    html_doc = f"""<!doctype html>
<html lang=\"zh-Hant-TW\">
<head>
  <meta charset=\"utf-8\">
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
  <title>{html.escape(report_title)}</title>
  <style>
    :root {{
      --bg: #0b1220;
      --paper: #ffffff;
      --ink: #0f172a;
      --muted: #475569;
      --line: #e2e8f0;
      --chip: #f1f5f9;
      --accent: #0ea5e9;
    }}
    html, body {{ margin:0; padding:0; }}
    body {{
      background: radial-gradient(1200px 600px at 15% -10%, rgba(14,165,233,.20), transparent 60%),
                  radial-gradient(900px 500px at 85% 0%, rgba(22,163,74,.16), transparent 55%),
                  linear-gradient(180deg, #0b1220 0%, #0b1220 35%, #0f172a 100%);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, \"PingFang TC\", \"Noto Sans TC\", \"Microsoft JhengHei\", system-ui, sans-serif;
    }}
    .wrap {{ max-width: 1180px; margin: 0 auto; padding: 28px 18px 60px; }}
    header {{ color: #e2e8f0; margin-bottom: 18px; }}
    header h1 {{ margin:0; font-size: 30px; letter-spacing: .3px; }}
    header .meta {{ margin-top: 8px; color:#94a3b8; font-size:13px; line-height:1.5; }}
    .paper {{
      background: var(--paper);
      border: 1px solid rgba(226,232,240,.25);
      border-radius: 14px;
      box-shadow: 0 20px 60px rgba(0,0,0,.35);
      overflow: hidden;
    }}
    .pad {{ padding: 22px 22px 20px; }}
    h2 {{ margin: 24px 0 10px; font-size: 20px; }}
    h3 {{ margin: 18px 0 10px; font-size: 17px; }}
    h4 {{ margin: 14px 0 8px; font-size: 15px; }}
    p {{ margin: 8px 0; color: var(--muted); line-height: 1.65; }}
    .note {{ background:#fef3c7; border:1px solid #fcd34d; border-radius:10px; padding:10px 12px; color:#7c2d12; }}
    .grid {{ display:grid; grid-template-columns: repeat(12, 1fr); gap:14px; }}
    .card {{ grid-column: span 12; border:1px solid var(--line); border-radius:12px; padding:14px; background:#fff; }}
    .grid2 {{ display:grid; grid-template-columns: 1fr; gap:14px; }}
    @media (min-width: 960px) {{
      .half {{ grid-column: span 6; }}
      .third {{ grid-column: span 4; }}
      .grid2 {{ grid-template-columns: 1fr 1fr; }}
    }}
    figure {{ margin: 14px 0; padding: 12px; border:1px solid var(--line); border-radius:12px; background:#fff; }}
    figure img {{ width:100%; height:auto; display:block; }}
    figcaption {{ margin-top:8px; font-size:12px; color:var(--muted); }}
    table {{ width:100%; border-collapse: collapse; border:1px solid var(--line); font-size:13px; margin-top:10px; }}
    thead th {{ background:#0f172a; color:#f8fafc; text-align:left; padding:9px 10px; font-weight:700; }}
    tbody td {{ border-top:1px solid var(--line); padding:8px 10px; vertical-align:top; color:#0f172a; }}
    tbody tr:nth-child(even) td {{ background:#f8fafc; }}
    .airport {{ border-top: 3px solid #e2e8f0; padding-top: 14px; margin-top: 20px; }}
    .footer {{ padding: 14px 22px 24px; border-top:1px solid var(--line); background:#f8fafc; color:var(--muted); font-size:12px; line-height:1.6; }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
  </style>
</head>
<body>
  <div class=\"wrap\">
    <header>
      <h1>{html.escape(report_title)}</h1>
      <div class=\"meta\">
        來源 PDF：<b>{html.escape(SOURCE_PDF_LABEL)}</b><br>
        期間：{html.escape(period_detail)}<br>
        生成時間：{html.escape(period_now)}
      </div>
    </header>

    <div class=\"paper\">
      <div class=\"pad\">
        <div class=\"note\">
          <b>避免重複計算原則：</b>全機場總數據僅取自 <code>表36/總計</code>；各機場總數據僅取自各自 <code>表36-x/總計</code>。不把航點匯總列與航空公司明細列再次相加。
        </div>

        <h2>一、全部機場總數據</h2>
        <div class=\"grid\">
          <div class=\"card third\">{summary_table}</div>
          <div class=\"card third\">{html_table(["分類", "航班", "座位", "載客", "載客率"], [["國際航線(含港澳)", fmt_int(national_intl.metrics.flights_total) if national_intl else "-", fmt_int(national_intl.metrics.seats_total) if national_intl else "-", fmt_int(national_intl.metrics.pax_total) if national_intl else "-", fmt_pct(national_intl.metrics.lf_total_calc) if national_intl else "-"], ["兩岸航線", fmt_int(national_cross.metrics.flights_total) if national_cross else "-", fmt_int(national_cross.metrics.seats_total) if national_cross else "-", fmt_int(national_cross.metrics.pax_total) if national_cross else "-", fmt_pct(national_cross.metrics.lf_total_calc) if national_cross else "-"]])}</div>
          <div class=\"card third\">{mix_table}</div>
        </div>

        <div class=\"grid\">
          <div class=\"card half\"><h3>全機場全部航點</h3>{top_dest_table}{img_figure(chart_dest_all, "全機場全部航點：載客人數")}{img_figure(chart_lf_all, "全機場全部航點：載客率")}</div>
          <div class=\"card half\"><h3>全機場全部航空公司</h3>{top_airline_table}{img_figure(chart_airline_all, "全機場全部航空公司：載客人數")}</div>
        </div>

        <div class=\"grid\">
          <div class=\"card half\"><h3>區域與航程（全部）</h3>{region_table}{haul_table}{img_figure(chart_region, "全機場：區域運能(座位)規模")}</div>
          <div class=\"card half\"><h3>市場結構與分布（全部）</h3>{img_figure(chart_hhi, "全機場：全部航點市場集中度(HHI)（由低到高）")}{hhi_table}{img_figure(chart_scatter, "全機場航點散佈：座位數 vs 載客率")}</div>
        </div>

        <h2>二、個別機場資料</h2>
        {airport_totals_table}
        <div class=\"grid\">
          <div class=\"card half">{img_figure(chart_airport_pax, "各機場載客人數比較")}</div>
          <div class=\"card half">{img_figure(chart_airport_lf, "各機場載客率比較")}</div>
        </div>

        <h2>三、個別機場深度分析</h2>
        {''.join(airport_detail_html)}
      </div>

      <div class=\"footer\">
        <div><b>資料層級</b>：本報告同時輸出「全部機場總數據」與「個別機場資料」，並保留航點與航空公司兩層明細供追溯。</div>
        <div><b>輸出檔案</b>：<code>report_airports_{period_tag}_loadfactor.html</code>、<code>report_airports_{period_tag}_loadfactor.pdf</code>、以及 CSV 明細檔。</div>
      </div>
    </div>
  </div>
</body>
</html>
"""

    out_path = OUT_DIR / f"report_airports_{period_tag}_loadfactor.html"
    write_text(out_path, html_doc)
    return out_path


def enhance_html_with_tabs_and_sorting(html_path: Path) -> None:
    content = html_path.read_text(encoding="utf-8")

    tab_nav = (
        '<div class="tabs">'
        '<button class="tab-btn active" data-tab-target="page-national">全部機場總覽</button>'
        '<button class="tab-btn" data-tab-target="page-airports">機場比較</button>'
        '<button class="tab-btn" data-tab-target="page-deep">機場深度分析</button>'
        '</div>'
    )
    content = content.replace(
        "<h2>一、全部機場總數據</h2>",
        tab_nav + '<section class="tab-panel active" data-tab-panel="page-national"><h2>一、全部機場總數據</h2>',
        1,
    )
    content = content.replace(
        "<h2>二、個別機場資料</h2>",
        '</section><section class="tab-panel" data-tab-panel="page-airports"><h2>二、個別機場資料</h2>',
        1,
    )
    content = content.replace(
        "<h2>三、個別機場深度分析</h2>",
        '</section><section class="tab-panel" data-tab-panel="page-deep"><h2>三、個別機場深度分析</h2>',
        1,
    )
    content = content.replace(
        "      </div>\n\n      <div class=\"footer\">",
        "        </section>\n      </div>\n\n      <div class=\"footer\">",
        1,
    )

    style_inject = """
    .tabs { display:flex; gap:10px; flex-wrap:wrap; margin: 12px 0 16px; }
    .tab-btn { border:1px solid #cbd5e1; background:#fff; color:#0f172a; border-radius:999px; padding:7px 12px; font-size:13px; cursor:pointer; }
    .tab-btn.active { background:#0f172a; color:#fff; border-color:#0f172a; }
    .tab-panel { display:none; }
    .tab-panel.active { display:block; }
    table.sortable thead th { cursor:pointer; }
    table.sortable thead th[data-order="asc"]::after { content:" ▲"; font-size:11px; }
    table.sortable thead th[data-order="desc"]::after { content:" ▼"; font-size:11px; }
    @media print {
      .tabs { display:none !important; }
      .tab-panel { display:block !important; }
    }
"""
    content = content.replace("</style>", style_inject + "\n  </style>", 1)

    # Mark all report tables sortable for client-side sorting.
    content = content.replace("<table>", '<table class="sortable">')

    script_inject = """
  <script>
    (function () {
      function setupTabs() {
        const buttons = Array.from(document.querySelectorAll(".tab-btn"));
        const panels = Array.from(document.querySelectorAll(".tab-panel"));
        if (!buttons.length || !panels.length) return;
        function activate(target) {
          buttons.forEach((btn) => btn.classList.toggle("active", btn.dataset.tabTarget === target));
          panels.forEach((panel) => panel.classList.toggle("active", panel.dataset.tabPanel === target));
        }
        buttons.forEach((btn) => btn.addEventListener("click", () => activate(btn.dataset.tabTarget)));
        activate(buttons[0].dataset.tabTarget);
      }

      function parseValue(text) {
        const cleaned = text.trim().replace(/,/g, "").replace(/%/g, "");
        const numeric = Number.parseFloat(cleaned.replace(/[^0-9+\\-.]/g, ""));
        if (!Number.isNaN(numeric)) return { type: "num", value: numeric };
        return { type: "text", value: text.trim().toLocaleLowerCase() };
      }

      function setupSort() {
        document.querySelectorAll("table.sortable thead th").forEach((th, idx) => {
          th.addEventListener("click", () => {
            const table = th.closest("table");
            const tbody = table && table.querySelector("tbody");
            if (!tbody) return;
            const rows = Array.from(tbody.querySelectorAll("tr"));
            const asc = th.dataset.order !== "asc";
            table.querySelectorAll("thead th").forEach((h) => {
              if (h !== th) h.dataset.order = "";
            });
            th.dataset.order = asc ? "asc" : "desc";
            rows.sort((a, b) => {
              const av = parseValue((a.children[idx] && a.children[idx].textContent) || "");
              const bv = parseValue((b.children[idx] && b.children[idx].textContent) || "");
              if (av.type === "num" && bv.type === "num") return asc ? av.value - bv.value : bv.value - av.value;
              const sa = String(av.value);
              const sb = String(bv.value);
              return asc ? sa.localeCompare(sb, "zh-Hant") : sb.localeCompare(sa, "zh-Hant");
            });
            rows.forEach((row) => tbody.appendChild(row));
          });
        });
      }

      setupTabs();
      setupSort();
    })();
  </script>
"""
    content = content.replace("</body>", script_inject + "\n</body>", 1)
    html_path.write_text(content, encoding="utf-8")


def build_formal_html_report(
    period_label: str,
    period_detail: str,
    nationwide: SectionData,
    airport_sections: list[SectionData],
    report_title: str,
    period_tag: str,
) -> Path:
    all_dest = real_destinations(nationwide.destination_rows)
    all_dest.sort(key=lambda row: row.metrics.pax_total, reverse=True)
    all_airline_agg = aggregate_airlines(nationwide.airline_rows)
    by_type = aggregate_simple(nationwide.airline_rows, key_fn=lambda row: row.airline_type)
    by_region = aggregate_simple(nationwide.airline_rows, key_fn=lambda row: row.region)
    by_haul = aggregate_simple(nationwide.airline_rows, key_fn=lambda row: row.haul)
    hhi = compute_hhi(nationwide.airline_rows)

    national_total = get_row_by_dest(nationwide.destination_rows, "總計")
    if not national_total:
        raise RuntimeError("未在表36找到總計列，無法生成正式報告")
    national_intl = get_row_by_dest(nationwide.destination_rows, "國際航線(含港澳)")
    national_cross = get_row_by_dest(nationwide.destination_rows, "兩岸航線")

    airport_total_rows: list[DestinationRow] = []
    for section in airport_sections:
        total_row = get_row_by_dest(section.destination_rows, "總計")
        if total_row:
            airport_total_rows.append(total_row)
    airport_total_rows.sort(key=lambda row: row.metrics.pax_total, reverse=True)

    route_group_agg: dict[str, dict[str, int | float]] = {}
    region_dest_count: dict[str, int] = defaultdict(int)
    region_airline_count: dict[str, set[str]] = defaultdict(set)
    haul_dest_count: dict[str, int] = defaultdict(int)
    type_airline_count: dict[str, set[str]] = defaultdict(set)
    type_dest_count: dict[str, set[str]] = defaultdict(set)

    for dest_row in all_dest:
        group_name = route_group_label(dest_row.dest, dest_row.region)
        item = route_group_agg.setdefault(group_name, {"dests": 0, "flights": 0, "seats": 0, "pax": 0})
        item["dests"] += 1
        item["flights"] += dest_row.metrics.flights_total
        item["seats"] += dest_row.metrics.seats_total
        item["pax"] += dest_row.metrics.pax_total
        region_dest_count[dest_row.region] += 1
        haul_dest_count[dest_row.haul] += 1

    for airline_row in nationwide.airline_rows:
        region_airline_count[airline_row.region].add(airline_row.airline)
        type_airline_count[airline_row.airline_type].add(airline_row.airline)
        type_dest_count[airline_row.airline_type].add(airline_row.dest)

    route_group_rows = sorted(
        [
            dict(
                group=group,
                dest_count=int(values["dests"]),
                flights=int(values["flights"]),
                seats=int(values["seats"]),
                pax=int(values["pax"]),
                lf=pct(int(values["pax"]), int(values["seats"])),
            )
            for group, values in route_group_agg.items()
        ],
        key=lambda item: (route_group_sort_key(str(item["group"])), -int(item["seats"]), str(item["group"])),
    )

    unknown_airlines = sorted({row.airline for row in nationwide.airline_rows if row.airline_type == AIRLINE_TYPE_UNKNOWN})
    unknown_destinations = sorted({row.dest for row in all_dest if row.region == REGION_UNKNOWN})

    def quantile(values: list[float], q: float) -> float:
        if not values:
            return 0.0
        if len(values) == 1:
            return float(values[0])
        idx = (len(values) - 1) * q
        lower = int(math.floor(idx))
        upper = int(math.ceil(idx))
        if lower == upper:
            return float(values[lower])
        weight = idx - lower
        return float(values[lower] * (1.0 - weight) + values[upper] * weight)

    def hhi_band(value: float) -> str:
        if value < 1500:
            return "低集中"
        if value < 2500:
            return "中度集中"
        return "高度集中"

    dest_lf_values = sorted(row.metrics.lf_total_calc for row in all_dest)
    unweighted_lf = (sum(dest_lf_values) / len(dest_lf_values)) if dest_lf_values else 0.0
    lf_std = (
        math.sqrt(sum((value - unweighted_lf) ** 2 for value in dest_lf_values) / len(dest_lf_values))
        if dest_lf_values
        else 0.0
    )
    inbound_outbound_gap = national_total.metrics.lf_in_calc - national_total.metrics.lf_out_calc
    top3_airports_pax = sum(row.metrics.pax_total for row in airport_total_rows[:3])

    hhi_values = [float(item["hhi"]) for item in hhi]
    hhi_low_count = sum(1 for value in hhi_values if value < 1500)
    hhi_mid_count = sum(1 for value in hhi_values if 1500 <= value < 2500)
    hhi_high_count = sum(1 for value in hhi_values if value >= 2500)

    period_now = datetime.now().strftime("%Y-%m-%d %H:%M")

    chart_region = FIG_DIR / "nationwide_regions_by_seats.svg"
    chart_dest_pax = FIG_DIR / "nationwide_all_destinations_by_pax.svg"
    chart_dest_lf = FIG_DIR / "nationwide_all_destinations_by_lf.svg"
    chart_airline_pax = FIG_DIR / "nationwide_all_airlines_by_pax.svg"
    chart_airport_pax = FIG_DIR / "airports_by_pax.svg"
    chart_airport_lf = FIG_DIR / "airports_by_loadfactor.svg"
    chart_hhi = FIG_DIR / "nationwide_routes_hhi_all.svg"
    chart_scatter = FIG_DIR / "nationwide_destinations_scatter.svg"

    def img_figure(path: Path, caption: str) -> str:
        relative = os.path.relpath(path, OUT_DIR)
        return (
            '<figure>'
            f'<img src="{html.escape(relative)}" alt="{html.escape(caption)}">'
            f"<figcaption>{html.escape(caption)}</figcaption>"
            "</figure>"
        )

    summary_table = html_table(
        ["指標", "合計", "入境", "出境"],
        [
            ["飛行架次(次)", fmt_int(national_total.metrics.flights_total), fmt_int(national_total.metrics.flights_in), fmt_int(national_total.metrics.flights_out)],
            ["座位總數(位)", fmt_int(national_total.metrics.seats_total), fmt_int(national_total.metrics.seats_in), fmt_int(national_total.metrics.seats_out)],
            ["載客人數(人)", fmt_int(national_total.metrics.pax_total), fmt_int(national_total.metrics.pax_in), fmt_int(national_total.metrics.pax_out)],
            ["載客率(%)", fmt_pct(national_total.metrics.lf_total_calc), fmt_pct(national_total.metrics.lf_in_calc), fmt_pct(national_total.metrics.lf_out_calc)],
        ],
        sortable=False,
    )

    flow_table = html_table(
        ["航線群組", "飛行架次(次)", "座位總數(位)", "載客人數(人)", "載客率(%)"],
        [
            [
                "國際航線(含港澳)",
                fmt_int(national_intl.metrics.flights_total) if national_intl else "-",
                fmt_int(national_intl.metrics.seats_total) if national_intl else "-",
                fmt_int(national_intl.metrics.pax_total) if national_intl else "-",
                fmt_pct(national_intl.metrics.lf_total_calc) if national_intl else "-",
            ],
            [
                "兩岸航線",
                fmt_int(national_cross.metrics.flights_total) if national_cross else "-",
                fmt_int(national_cross.metrics.seats_total) if national_cross else "-",
                fmt_int(national_cross.metrics.pax_total) if national_cross else "-",
                fmt_pct(national_cross.metrics.lf_total_calc) if national_cross else "-",
            ],
        ],
        sortable=False,
    )

    formula_table = html_table(
        ["指標", "計算公式", "說明"],
        [
            ["總載客率", "<code>載客人數 / 座位總數 × 100%</code>", "全報告統一以重算值為主，避免依賴來源四捨五入誤差。"],
            ["入境載客率", "<code>入境載客人數 / 入境座位數 × 100%</code>", "對應每一列的入境子欄位。"],
            ["出境載客率", "<code>出境載客人數 / 出境座位數 × 100%</code>", "對應每一列的出境子欄位。"],
            ["每班座位", "<code>座位總數 / 飛行架次</code>", "反映運能配置強度。"],
            ["每班載客", "<code>載客人數 / 飛行架次</code>", "反映單班載客效率。"],
            ["集中度(HHI)", "<code>Σ(各航空公司座位占比²) × 10,000</code>", "數值越高表示航點越集中；本報告圖表已由低到高排序。"],
        ],
        sortable=False,
    )

    descriptive_table = html_table(
        ["統計量", "航點載客率(%)"],
        [
            ["樣本數", fmt_int(len(dest_lf_values))],
            ["加權平均", fmt_pct(national_total.metrics.lf_total_calc)],
            ["非加權平均", fmt_pct(unweighted_lf)],
            ["標準差", fmt_float(lf_std, 2)],
            ["P10", fmt_pct(quantile(dest_lf_values, 0.10))],
            ["P25", fmt_pct(quantile(dest_lf_values, 0.25))],
            ["P50(中位數)", fmt_pct(quantile(dest_lf_values, 0.50))],
            ["P75", fmt_pct(quantile(dest_lf_values, 0.75))],
            ["P90", fmt_pct(quantile(dest_lf_values, 0.90))],
        ],
        sortable=False,
    )

    classification_table = html_table(
        ["分類面向", "本報告分類規則", "分類數量/覆蓋說明"],
        [
            ["航空公司類型", f"{AIRLINE_TYPE_FSC} / {AIRLINE_TYPE_LCC} / {AIRLINE_TYPE_OTHER} / {AIRLINE_TYPE_UNKNOWN}", f"本期航空公司 {fmt_int(len(all_airline_agg))} 家"],
            [
                "區域分類",
                "東北亞、東南亞、中國大陸(兩岸)、港澳、北美、歐洲、中東、大洋洲、太平洋島嶼、其他、未分類",
                f"本期航點 {fmt_int(len(all_dest))} 個",
            ],
            ["航程分類", "短程 / 中程 / 長程（依區域映射）", "可直接對照短中長程需求結構"],
            ["航線群組", "日本、韓國、中港澳、東南亞、美加、歐洲、中東、大洋洲/太平洋、其他", f"本期群組 {fmt_int(len(route_group_rows))} 類"],
        ],
        sortable=False,
    )

    classification_coverage_table = html_table(
        ["項目", "未知數量", "明細"],
        [
            ["未知航空公司類型", fmt_int(len(unknown_airlines)), html.escape(", ".join(unknown_airlines) if unknown_airlines else "無")],
            ["未知航點區域", fmt_int(len(unknown_destinations)), html.escape(", ".join(unknown_destinations) if unknown_destinations else "無")],
            [
                "處理策略",
                "-",
                "若執行參數為 <code>--unknown-policy fail</code>，腳本會停止並輸出 <code>unknown_classifications_yyyy-mm.json</code> 要求先補分類。",
            ],
        ],
        sortable=False,
    )

    region_table = html_table(
        ["區域", "航點數", "航空公司數", "飛行架次", "座位", "載客", "載客率", "座位占比", "載客占比"],
        [
            [
                html.escape(str(item["key"])),
                fmt_int(region_dest_count.get(str(item["key"]), 0)),
                fmt_int(len(region_airline_count.get(str(item["key"]), set()))),
                fmt_int(int(item["flights"])),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["pax"])),
                fmt_pct(float(item["lf"])),
                fmt_pct(pct(int(item["seats"]), national_total.metrics.seats_total)),
                fmt_pct(pct(int(item["pax"]), national_total.metrics.pax_total)),
            ]
            for item in by_region
        ],
        sortable=False,
    )

    type_table = html_table(
        ["航空公司類型", "航空公司數", "服務航點數", "飛行架次", "座位", "載客", "載客率", "座位占比", "載客占比"],
        [
            [
                html.escape(str(item["key"])),
                fmt_int(len(type_airline_count.get(str(item["key"]), set()))),
                fmt_int(len(type_dest_count.get(str(item["key"]), set()))),
                fmt_int(int(item["flights"])),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["pax"])),
                fmt_pct(float(item["lf"])),
                fmt_pct(pct(int(item["seats"]), national_total.metrics.seats_total)),
                fmt_pct(pct(int(item["pax"]), national_total.metrics.pax_total)),
            ]
            for item in by_type
        ],
        sortable=False,
    )

    haul_table = html_table(
        ["航程類型", "航點數", "飛行架次", "座位", "載客", "載客率", "座位占比", "載客占比"],
        [
            [
                html.escape(str(item["key"])),
                fmt_int(haul_dest_count.get(str(item["key"]), 0)),
                fmt_int(int(item["flights"])),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["pax"])),
                fmt_pct(float(item["lf"])),
                fmt_pct(pct(int(item["seats"]), national_total.metrics.seats_total)),
                fmt_pct(pct(int(item["pax"]), national_total.metrics.pax_total)),
            ]
            for item in by_haul
        ],
        sortable=False,
    )

    route_group_table = html_table(
        ["航線群組", "航點數", "飛行架次", "座位", "載客", "載客率", "座位占比", "載客占比"],
        [
            [
                html.escape(str(item["group"])),
                fmt_int(int(item["dest_count"])),
                fmt_int(int(item["flights"])),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["pax"])),
                fmt_pct(float(item["lf"])),
                fmt_pct(pct(int(item["seats"]), national_total.metrics.seats_total)),
                fmt_pct(pct(int(item["pax"]), national_total.metrics.pax_total)),
            ]
            for item in route_group_rows
        ],
        sortable=False,
    )

    airport_table = html_table(
        ["機場", "飛行架次", "座位", "載客", "載客率", "載客占全機場比重"],
        [
            [
                html.escape(row.airport_name),
                fmt_int(row.metrics.flights_total),
                fmt_int(row.metrics.seats_total),
                fmt_int(row.metrics.pax_total),
                fmt_pct(row.metrics.lf_total_calc),
                fmt_pct(pct(row.metrics.pax_total, national_total.metrics.pax_total)),
            ]
            for row in airport_total_rows
        ],
        sortable=False,
    )

    destinations_for_table = sorted(
        all_dest,
        key=lambda row: (route_group_sort_key(route_group_label(row.dest, row.region)), -row.metrics.pax_total, row.dest),
    )
    destination_full_table = html_table(
        ["航點", "航線群組", "區域", "航程", "飛行架次", "座位", "載客", "總載客率", "入境載客率", "出境載客率", "每班座位", "每班載客"],
        [
            [
                html.escape(row.dest),
                html.escape(route_group_label(row.dest, row.region)),
                html.escape(row.region),
                html.escape(row.haul),
                fmt_int(row.metrics.flights_total),
                fmt_int(row.metrics.seats_total),
                fmt_int(row.metrics.pax_total),
                fmt_pct(row.metrics.lf_total_calc),
                fmt_pct(row.metrics.lf_in_calc),
                fmt_pct(row.metrics.lf_out_calc),
                fmt_float(row.metrics.seats_per_flight, 1),
                fmt_float(row.metrics.pax_per_flight, 1),
            ]
            for row in destinations_for_table
        ],
        sortable=False,
    )

    airline_full_table = html_table(
        ["航空公司", "類型", "航點數", "飛行架次", "座位", "載客", "總載客率", "入境載客率", "出境載客率", "每班座位"],
        [
            [
                html.escape(str(item["airline"])),
                html.escape(str(item["airline_type"])),
                fmt_int(int(item["dest_count"])),
                fmt_int(int(item["flights"])),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["pax"])),
                fmt_pct(float(item["lf"])),
                fmt_pct(float(item["lf_in"])),
                fmt_pct(float(item["lf_out"])),
                fmt_float(float(item["seats_per_flight"]), 1),
            ]
            for item in all_airline_agg
        ],
        sortable=False,
    )

    dest_index = {row.dest: row for row in all_dest}
    hhi_full_table = html_table(
        ["航點", "航線群組", "區域", "座位", "航空公司數", "HHI", "集中度等級", "前三大航空公司(座位)"],
        [
            [
                html.escape(str(item["dest"])),
                html.escape(route_group_label(str(item["dest"]), dest_index[str(item["dest"])].region) if str(item["dest"]) in dest_index else "其他航線"),
                html.escape(dest_index[str(item["dest"])].region if str(item["dest"]) in dest_index else REGION_UNKNOWN),
                fmt_int(int(item["seats"])),
                fmt_int(int(item["airlines"])),
                fmt_float(float(item["hhi"]), 0),
                hhi_band(float(item["hhi"])),
                html.escape(str(item["top3"])),
            ]
            for item in hhi
        ],
        sortable=False,
    )

    nationwide_group_tables_html, _ = render_grouped_route_airline_tables(nationwide)

    airports_lead = airport_total_rows[0] if airport_total_rows else None
    regions_lead = by_region[0] if by_region else None
    groups_lead = route_group_rows[0] if route_group_rows else None

    html_doc = f"""<!doctype html>
<html lang="zh-Hant-TW">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(report_title)}</title>
  <style>
    @page {{ size: A4; margin: 1.8cm; }}
    :root {{
      --ink: #0f172a;
      --muted: #475569;
      --line: #dbe2ea;
      --accent: #1d4ed8;
      --paper: #ffffff;
      --soft: #f8fafc;
    }}
    html, body {{ margin:0; padding:0; background:#f1f5f9; color:var(--ink); }}
    body {{ font-family:"Noto Serif TC","PingFang TC","Microsoft JhengHei",serif; }}
    .page {{ width:100%; max-width:20cm; margin:0 auto; background:var(--paper); }}
    .cover {{
      min-height:25.5cm;
      display:flex;
      flex-direction:column;
      justify-content:center;
      text-align:center;
      padding:0 1.5cm;
      background:
        radial-gradient(1000px 500px at 15% -10%, rgba(29,78,216,0.18), transparent 55%),
        radial-gradient(900px 480px at 85% 0%, rgba(14,165,233,0.14), transparent 55%),
        linear-gradient(180deg, #ffffff 0%, #f8fafc 100%);
    }}
    .cover h1 {{ margin:0 0 16px; font-size:34px; line-height:1.3; }}
    .cover h2 {{ margin:0 0 26px; font-size:20px; font-weight:600; color:#1e3a8a; }}
    .meta {{ color:var(--muted); font-size:12.5px; line-height:1.8; }}
    .content {{ padding:1.2cm 1.25cm 1.4cm; }}
    .page-break {{ page-break-after: always; break-after: page; }}
    h2 {{ margin:0 0 10px; font-size:22px; color:#0b1738; border-left:4px solid var(--accent); padding-left:10px; }}
    h3 {{ margin:16px 0 8px; font-size:16px; color:#1e3a8a; }}
    h4 {{ margin:12px 0 6px; font-size:14px; color:#1e293b; }}
    p, li {{ margin:6px 0; font-size:12px; line-height:1.75; color:#1f2937; }}
    .muted {{ color:var(--muted); }}
    .chipline {{ margin:8px 0 12px; font-size:11px; color:#334155; }}
    .chip {{
      display:inline-block;
      border:1px solid #cbd5e1;
      border-radius:999px;
      padding:2px 8px;
      margin:2px 6px 2px 0;
      background:#f8fafc;
    }}
    .note {{
      border-left:4px solid #f59e0b;
      background:#fffbeb;
      color:#78350f;
      padding:8px 10px;
      margin:8px 0 12px;
      font-size:11.5px;
    }}
    table {{ width:100%; border-collapse:collapse; border:1px solid var(--line); margin:8px 0 12px; font-size:10.5px; }}
    thead th {{ background:#111827; color:#f8fafc; text-align:left; padding:6px 7px; }}
    tbody td {{ border-top:1px solid var(--line); padding:5px 7px; vertical-align:top; }}
    tbody tr:nth-child(even) td {{ background:var(--soft); }}
    .sort-btn {{ background:transparent; border:0; color:inherit; text-align:left; width:100%; padding:0; font:inherit; }}
    figure {{ margin:10px 0 14px; border:1px solid var(--line); border-radius:8px; padding:10px; background:#fff; }}
    figure img {{ width:100%; height:auto; display:block; }}
    figcaption {{ margin-top:7px; font-size:10px; color:var(--muted); }}
    .toc ol {{ margin:4px 0 0 18px; padding:0; }}
    .footer-note {{ border-top:1px solid var(--line); margin-top:18px; padding-top:10px; font-size:10.5px; color:var(--muted); }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace; font-size: 0.92em; }}
  </style>
</head>
<body>
  <div class="page">
    <section class="cover">
      <h1>{html.escape(report_title)}</h1>
      <h2>機場載客率多維度研究報告（正式版）</h2>
      <div class="meta">
        來源 PDF：{html.escape(SOURCE_PDF_LABEL)}<br>
        分析期間：{html.escape(period_detail)}<br>
        產出時間：{html.escape(period_now)}<br>
        研究對象：臺灣全部機場國際及兩岸定期航線（含全機場、各機場、航點與航空公司層級）
      </div>
    </section>

    <div class="page-break"></div>
    <section class="content">
      <h2>摘要</h2>
      <p>本報告以民航月報表36系列資料為唯一母體，對同一期全機場與各機場資料進行一致口徑分析。研究重點在於：一、提供全量航點與航空公司資料，不採僅列前幾名的展示方式；二、同時提供營運規模、載客效率與市場集中度三類指標；三、將分類規則、公式與圖表閱讀方法完整揭露，確保報告可重現與可稽核。</p>
      <ul>
        <li>全機場飛行架次：{fmt_int(national_total.metrics.flights_total)} 架次</li>
        <li>全機場座位總數：{fmt_int(national_total.metrics.seats_total)} 位</li>
        <li>全機場載客人數：{fmt_int(national_total.metrics.pax_total)} 人</li>
        <li>全機場整體載客率：{fmt_pct(national_total.metrics.lf_total_calc)}（入境 {fmt_pct(national_total.metrics.lf_in_calc)}，出境 {fmt_pct(national_total.metrics.lf_out_calc)}，差值 {inbound_outbound_gap:+.1f}%）</li>
      </ul>
      <div class="chipline">
        <span class="chip">航點樣本數：{fmt_int(len(all_dest))}</span>
        <span class="chip">航空公司樣本數：{fmt_int(len(all_airline_agg))}</span>
        <span class="chip">機場樣本數：{fmt_int(len(airport_total_rows))}</span>
        <span class="chip">HHI 低/中/高集中：{fmt_int(hhi_low_count)}/{fmt_int(hhi_mid_count)}/{fmt_int(hhi_high_count)}</span>
      </div>
      <div class="toc">
        <h3>章節目錄</h3>
        <ol>
          <li>研究設計與方法</li>
          <li>總體營運結果與分布</li>
          <li>分類分析：區域、航空公司類型、航程與航線群組</li>
          <li>機場層級比較</li>
          <li>航點與航空公司全量分析</li>
          <li>市場集中度與競爭結構</li>
          <li>結論、限制與建議</li>
          <li>附錄（全量明細表）</li>
        </ol>
      </div>
    </section>

    <div class="page-break"></div>
    <section class="content">
      <h2>1. 研究設計與方法</h2>
      <h3>1.1 資料來源與範圍</h3>
      <p>資料來源為民航月報表36系列。全機場總體僅以 <code>表36 / 總計</code> 為唯一母數；各機場僅以各自 <code>表36-x / 總計</code> 為母數。此口徑可避免把「航點匯總列」與「航點下航空公司明細列」重複加總，確保人數、座位與架次不重算。</p>
      {summary_table}
      {flow_table}

      <h3>1.2 數據處理流程</h3>
      <ol>
        <li>將來源 PDF 轉為固定版面文字，僅擷取表36家族區段。</li>
        <li>辨識 12 欄位指標列（航點匯總）與 13 欄位指標列（航司明細）。</li>
        <li>重算所有載客率（總/入境/出境）並保留來源原值供比對。</li>
        <li>依航點與航司映射分類，建立區域、航程、航空公司類型、航線群組欄位。</li>
        <li>輸出 HTML/PDF 與 CSV，並對未知分類依策略執行阻擋或放行。</li>
      </ol>
      <div class="note">
        本期入境與出境載客率差值為 {inbound_outbound_gap:+.1f}%。該指標可用於判讀季節性返台或出遊需求傾向。
      </div>

      <h3>1.3 分類體系與覆寫機制</h3>
      <p>分類預設採內建映射，並允許使用者透過 <code>classification_overrides.json</code> 動態覆寫，不需要改動程式碼即可擴充新航點與新航司。</p>
      {classification_table}
      {classification_coverage_table}

      <h3>1.4 指標定義與公式</h3>
      {formula_table}
      <p class="muted">本報告後續圖表皆引用上述重算指標，因此不同頁面之同名數值可互相稽核。</p>
    </section>

    <div class="page-break"></div>
    <section class="content">
      <h2>2. 總體營運結果與分布</h2>
      <h3>2.1 航點載客率分布統計</h3>
      {descriptive_table}
      <p>加權平均載客率為 {fmt_pct(national_total.metrics.lf_total_calc)}，非加權平均為 {fmt_pct(unweighted_lf)}，兩者差異反映高運能航點對整體結果的權重效果。標準差為 {fmt_float(lf_std, 2)}，表示航點間需求強度存在可觀異質性。</p>

      <h3>2.2 圖表解讀：全航點運量與載客率</h3>
      {img_figure(chart_dest_pax, "圖2-1 全機場全部航點：載客人數（全量）")}
      <p>圖2-1按載客人數呈現全部航點（非 top N 節錄），可直接看到全樣本的長尾結構。該圖用於判讀市場規模，不用於判讀效率。</p>
      {img_figure(chart_dest_lf, "圖2-2 全機場全部航點：載客率（全量）")}
      <p>圖2-2按載客率呈現全部航點，與圖2-1搭配可區分「高量高效」、「高量低效」、「低量高效」三種營運樣態。</p>
      {img_figure(chart_airline_pax, "圖2-3 全機場全部航空公司：載客人數（全量）")}
      <p>圖2-3用於檢視航空公司載客規模。若需效率比較，應與第5章全量航空公司表搭配，避免只看規模導致偏誤。</p>
    </section>

    <div class="page-break"></div>
    <section class="content">
      <h2>3. 分類分析：區域、航空公司類型、航程與航線群組</h2>
      <h3>3.1 區域分析</h3>
      {region_table}
      {img_figure(chart_region, "圖3-1 區域運能分布（座位）")}
      <p>區域分析同時呈現航點數、航空公司數與座位/載客占比。{f"本期座位規模最大區域為 {regions_lead['key']}（座位占比 {fmt_pct(pct(int(regions_lead['seats']), national_total.metrics.seats_total))}）。" if regions_lead else ""}</p>

      <h3>3.2 航空公司類型分析（全服務/廉航/其他）</h3>
      {type_table}
      <p>此表以航空公司類型作為供給結構切面，顯示不同商業模式在航點覆蓋與載客效率上的差異。因採全量樣本，結果可直接對照月度策略調整。</p>

      <h3>3.3 航程分析（短程/中程/長程）</h3>
      {haul_table}
      <p>航程分析用於評估需求彈性與運能配置。長程通常受航班頻次與機型限制，短程則更受票價競爭與替代目的地影響。</p>

      <h3>3.4 航線群組分析（日本、韓國、中港澳等）</h3>
      {route_group_table}
      <p>{f"以載客量觀察，本期主要群組為 {groups_lead['group']}（載客占比 {fmt_pct(pct(int(groups_lead['pax']), national_total.metrics.pax_total))}）。" if groups_lead else ""}此分組可直接用於航線組合管理與資源配置討論。</p>
    </section>

    <div class="page-break"></div>
    <section class="content">
      <h2>4. 機場層級比較</h2>
      {airport_table}
      {img_figure(chart_airport_pax, "圖4-1 各機場載客人數比較")}
      {img_figure(chart_airport_lf, "圖4-2 各機場載客率比較")}
      <p>{f"載客量最高機場為 {airports_lead.airport_name}，占全機場 {fmt_pct(pct(airports_lead.metrics.pax_total, national_total.metrics.pax_total))}。" if airports_lead else ""}前3機場合計占比 {fmt_pct(pct(top3_airports_pax, national_total.metrics.pax_total))}，可作為機場營運集中度參考。</p>
    </section>

    <div class="page-break"></div>
    <section class="content">
      <h2>5. 航點與航空公司全量分析</h2>
      <h3>5.1 全航點表（完整樣本）</h3>
      <p>下表為全量航點（非 top/bottom 節錄），每一列均含航線群組、區域、航程、架次、座位、載客與入出境載客率。</p>
      {destination_full_table}

      <h3>5.2 全航空公司表（完整樣本）</h3>
      <p>下表為全量航空公司（非 top/bottom 節錄），可直接檢視各公司航點覆蓋、運能規模與效率差異。</p>
      {airline_full_table}
    </section>

    <div class="page-break"></div>
    <section class="content">
      <h2>6. 市場集中度與競爭結構</h2>
      <h3>6.1 HHI 全樣本分析</h3>
      <p>HHI 以航點為單位、以座位占比計算，圖表由低到高排序。低集中代表競爭較分散，高集中代表單一或少數航空公司主導。</p>
      {img_figure(chart_hhi, "圖6-1 全航點市場集中度 HHI（由低到高）")}
      {hhi_full_table}
      <p>本期低集中航點 {fmt_int(hhi_low_count)} 個、中度集中航點 {fmt_int(hhi_mid_count)} 個、高度集中航點 {fmt_int(hhi_high_count)} 個。此結構可作為價格競爭與運能擴張風險評估依據。</p>

      <h3>6.2 規模與效率散佈</h3>
      {img_figure(chart_scatter, "圖6-2 航點座位規模（對數）與載客率散佈圖")}
      <p>散佈圖可同時觀察規模與效率。若某航點位於右下象限（高規模低載客率），通常意味供給超前需求；位於左上象限（低規模高載客率）則可能具備增班或機型上調潛力。</p>
    </section>

    <div class="page-break"></div>
    <section class="content">
      <h2>7. 結論、限制與建議</h2>
      <h3>7.1 主要結論</h3>
      <ol>
        <li>全機場整體載客率為 {fmt_pct(national_total.metrics.lf_total_calc)}，入境與出境存在 {inbound_outbound_gap:+.1f}% 的方向性差異。</li>
        <li>分類分析顯示市場並非單一結構，區域、航程、航空公司類型與航線群組均呈現不同供需特徵。</li>
        <li>集中度分析證實不同航點競爭強度差異顯著，營運策略不宜以單一政策套用全部航點。</li>
      </ol>

      <h3>7.2 研究限制</h3>
      <ol>
        <li>本報告僅使用當期月資料，不直接推論年度趨勢，若要做季節性檢定應串接多期樣本。</li>
        <li>分類映射仍需持續維護；新航點與新航司若未先補分類，會被標記為未分類並觸發管控策略。</li>
        <li>HHI以座位供給計算，反映供給端集中度；若要分析收入集中度，應另納入票收資料。</li>
      </ol>

      <h3>7.3 實務建議</h3>
      <ol>
        <li>針對高規模低效率航點，先檢查班次時段與機型配置，再評估促銷或聯營策略。</li>
        <li>針對低集中且需求穩定航點，可優先評估增加合作航司以提升連通性。</li>
        <li>將本報告月度化並固定分類覆寫流程，形成可追蹤的機場營運監測框架。</li>
      </ol>
    </section>

    <div class="page-break"></div>
    <section class="content">
      <h2>附錄 A：全機場分航點、分公司完整明細</h2>
      <p>以下表格以航線群組分段，逐航點列示「合計列」與「各航空公司列」，完整覆蓋本期全部資料。</p>
      {nationwide_group_tables_html}

      <div class="footer-note">
        輸出檔案索引：<code>report_airports_{period_tag}_formal.html</code>、<code>report_airports_{period_tag}_formal.pdf</code>、<code>all_sections_destinations_{period_tag}.csv</code>、<code>all_sections_airline_routes_{period_tag}.csv</code>、<code>airport_route_airline_detail_{period_tag}.csv</code>。
      </div>
    </section>
  </div>
</body>
</html>
"""

    out_path = OUT_DIR / f"report_airports_{period_tag}_formal.html"
    write_text(out_path, html_doc)
    return out_path


def find_chrome_binary() -> str | None:
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "google-chrome",
        "chromium",
        "chromium-browser",
    ]
    for candidate in candidates:
        if os.path.isabs(candidate):
            if Path(candidate).exists():
                return candidate
        else:
            resolved = shutil.which(candidate)
            if resolved:
                return resolved
    return None


def html_to_pdf(html_path: Path, pdf_path: Path) -> None:
    chrome = find_chrome_binary()
    if not chrome:
        raise RuntimeError("找不到 Chrome/Chromium，無法將 HTML 轉成 PDF")

    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    file_url = html_path.resolve().as_uri()

    attempts = [
        ["--headless=new"],
        ["--headless"],
        ["--headless=new", "--no-sandbox"],
        ["--headless", "--no-sandbox"],
    ]

    last_error = None
    for idx, extra_flags in enumerate(attempts, start=1):
        profile_dir = WORK_DIR / f"chrome-profile-{os.getpid()}-{int(time.time() * 1000)}-{idx}"
        profile_dir.mkdir(parents=True, exist_ok=True)
        command = [
            chrome,
            *extra_flags,
            "--disable-gpu",
            "--allow-file-access-from-files",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={profile_dir}",
            "--print-to-pdf-no-header",
            f"--print-to-pdf={pdf_path}",
            file_url,
        ]
        try:
            proc = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )

            deadline = time.monotonic() + 120.0
            last_size = -1
            stable_ticks = 0

            while True:
                if pdf_path.exists():
                    size = pdf_path.stat().st_size
                    if size > 0:
                        if size == last_size:
                            stable_ticks += 1
                        else:
                            stable_ticks = 0
                            last_size = size

                        # File size unchanged for 2 cycles => treat as complete.
                        if stable_ticks >= 2:
                            os.killpg(proc.pid, signal.SIGTERM)
                            try:
                                proc.wait(timeout=2)
                            except subprocess.TimeoutExpired:
                                os.killpg(proc.pid, signal.SIGKILL)
                            return

                if proc.poll() is not None:
                    break

                if time.monotonic() > deadline:
                    os.killpg(proc.pid, signal.SIGKILL)
                    last_error = "timeout after 120s"
                    break

                time.sleep(1)

            _, stderr = proc.communicate()
            if proc.returncode == 0 and pdf_path.exists() and pdf_path.stat().st_size > 0:
                return

            if last_error is None:
                last_error = stderr.decode("utf-8", errors="replace") or f"exit code {proc.returncode}"
        except Exception as exc:
            last_error = str(exc)

    raise RuntimeError(f"Chrome 轉 PDF 失敗：{last_error or 'unknown error'}")


def build_report(report_title: str, generate_pdf: bool, unknown_policy: str) -> dict[str, Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    sections = parse_table36_family()
    if "36" not in sections:
        raise RuntimeError("未找到表36（全部機場）區段，請確認輸入PDF格式。")

    period_label, period_detail, period_tag = detect_period()
    unknown_pending_file = enforce_unknown_classification_policy(sections, period_tag, unknown_policy)

    all_dest_rows: list[DestinationRow] = []
    all_airline_rows: list[AirlineRouteRow] = []
    for section_key in sorted(sections.keys(), key=section_sort_key):
        section = sections[section_key]
        all_dest_rows.extend(section.destination_rows)
        all_airline_rows.extend(section.airline_rows)

    # CSV outputs
    destinations_csv = OUT_DIR / f"all_sections_destinations_{period_tag}.csv"
    airlines_csv = OUT_DIR / f"all_sections_airline_routes_{period_tag}.csv"
    write_csv_destinations(all_dest_rows, destinations_csv)
    write_csv_airline_rows(all_airline_rows, airlines_csv)

    # Airport totals CSV based on each 36-x total row
    airport_totals_csv = OUT_DIR / f"airport_totals_{period_tag}.csv"
    national_total = get_row_by_dest(sections["36"].destination_rows, "總計")
    if not national_total:
        raise RuntimeError("表36缺少總計列")

    airport_sections = [sections[key] for key in sorted(sections.keys(), key=section_sort_key) if key != "36"]
    with airport_totals_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "section_key",
                "airport_name",
                "flights_total",
                "seats_total",
                "pax_total",
                "lf_total_calc",
                "pax_share_of_national_pct",
            ]
        )
        for section in airport_sections:
            total_row = get_row_by_dest(section.destination_rows, "總計")
            if not total_row:
                continue
            writer.writerow(
                [
                    section.section_key,
                    section.airport_name,
                    total_row.metrics.flights_total,
                    total_row.metrics.seats_total,
                    total_row.metrics.pax_total,
                    round(total_row.metrics.lf_total_calc, 4),
                    round(pct(total_row.metrics.pax_total, national_total.metrics.pax_total), 4),
                ]
            )

    route_airline_detail_csv = OUT_DIR / f"airport_route_airline_detail_{period_tag}.csv"
    grouped_records: list[dict[str, object]] = []
    for section in airport_sections:
        _, records = render_grouped_route_airline_tables(section)
        grouped_records.extend(records)

    with route_airline_detail_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "section_key",
                "airport_name",
                "route_group",
                "region",
                "destination",
                "airline",
                "airline_type",
                "flights_total",
                "seats_total",
                "pax_total",
                "lf_total_calc",
                "lf_in_calc",
                "lf_out_calc",
            ]
        )
        for record in grouped_records:
            writer.writerow(
                [
                    record["section_key"],
                    record["airport_name"],
                    record["route_group"],
                    record["region"],
                    record["destination"],
                    record["airline"],
                    record["airline_type"],
                    record["flights_total"],
                    record["seats_total"],
                    record["pax_total"],
                    record["lf_total_calc"],
                    record["lf_in_calc"],
                    record["lf_out_calc"],
                ]
            )

    html_path = build_html_report(
        period_label=period_label,
        period_detail=period_detail,
        sections=sections,
        nationwide=sections["36"],
        airport_sections=airport_sections,
        report_title=report_title or f"臺灣各機場 {period_label} 載客率分析報告",
        period_tag=period_tag,
    )
    enhance_html_with_tabs_and_sorting(html_path)

    formal_html_path = build_formal_html_report(
        period_label=period_label,
        period_detail=period_detail,
        nationwide=sections["36"],
        airport_sections=airport_sections,
        report_title=(report_title or f"臺灣各機場 {period_label} 載客率分析報告") + "（正式版）",
        period_tag=period_tag,
    )

    outputs = {
        "html_report": html_path,
        "html_report_formal": formal_html_path,
        "destinations_csv": destinations_csv,
        "airline_routes_csv": airlines_csv,
        "airport_totals_csv": airport_totals_csv,
        "airport_route_airline_detail_csv": route_airline_detail_csv,
    }
    if unknown_pending_file:
        outputs["unknown_classifications_file"] = unknown_pending_file

    if generate_pdf:
        pdf_path_detail = OUT_DIR / f"report_airports_{period_tag}_loadfactor.pdf"
        pdf_path_formal = OUT_DIR / f"report_airports_{period_tag}_formal.pdf"
        html_to_pdf(html_path, pdf_path_detail)
        html_to_pdf(formal_html_path, pdf_path_formal)
        outputs["pdf_report"] = pdf_path_detail
        outputs["pdf_report_formal"] = pdf_path_formal

    return outputs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate Taiwan airport load-factor reports from CAA monthly PDF (Table 36 family)."
    )
    parser.add_argument("--pdf", required=True, help="Input PDF path")
    parser.add_argument(
        "--run-dir",
        default="",
        help="Run directory for outputs (default: ./airport-loadfactor-<pdf-stem>)",
    )
    parser.add_argument(
        "--title",
        default="",
        help="Report title override",
    )
    parser.add_argument(
        "--no-pdf",
        action="store_true",
        help="Skip PDF generation (HTML only)",
    )
    parser.add_argument(
        "--classification-file",
        default=str(DEFAULT_CLASSIFICATION_FILE),
        help="JSON file for classification overrides (airline_type/destination_region/route_group_by_destination)",
    )
    parser.add_argument(
        "--unknown-policy",
        choices=["fail", "allow"],
        default="fail",
        help="How to handle unknown airline/destination classifications: fail(default) or allow",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    pdf_path = Path(args.pdf).expanduser().resolve()
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    if args.run_dir:
        run_dir = Path(args.run_dir).expanduser().resolve()
    else:
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", pdf_path.stem)
        run_dir = (Path.cwd() / f"airport-loadfactor-{safe_stem}").resolve()

    configure_paths(pdf_path=pdf_path, run_dir=run_dir)
    classification_file = Path(args.classification_file).expanduser().resolve()
    load_classification_overrides(classification_file)

    outputs = build_report(
        report_title=args.title,
        generate_pdf=not args.no_pdf,
        unknown_policy=args.unknown_policy,
    )

    print("OK")
    for key, value in outputs.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
