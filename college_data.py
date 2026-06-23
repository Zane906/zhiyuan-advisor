# -*- coding: utf-8 -*-
"""College admission database - loads from JSON data file"""

import json
import os, sys
from typing import Optional, List, Dict

DATA_FILE = os.path.join(sys._MEIPASS, "data.json") if getattr(sys, "_MEIPASS", False) else os.path.join(os.path.dirname(__file__), "data.json")


class CollegeDatabase:
    """中国高校录取数据库，支持按省份、分数、批次等条件查询"""

    def __init__(self, data_path: str = DATA_FILE):
        with open(data_path, "r", encoding="utf-8") as f:
            self._data = json.load(f)
        # Build university lookup
        self._univs = {u["id"]: u for u in self._data["universities"]}
        # Parse admission_scores into structured index
        self._score_index = {}
        for key, entries in self._data["admission_scores"].items():
            # key format: "province_track_year"
            parts = key.rsplit("_", 1)
            track_year = parts[0].rsplit("_", 1)
            prov = track_year[0]
            track = track_year[1]
            year = int(parts[1])
            full_key = (prov, track)
            if full_key not in self._score_index:
                self._score_index[full_key] = {}
            self._score_index[full_key][year] = entries

    def get_all_universities(self, limit: int = 200) -> List[Dict]:
        """获取所有院校基本信息"""
        return sorted(self._data["universities"], key=lambda x: x.get("rank", 999))[:limit]

    def get_university(self, univ_id: str) -> Optional[Dict]:
        """获取单所院校详细信息"""
        return self._univs.get(univ_id)

    def search_universities(self, keyword: str = "", tier: str = "", province: str = ""):
        """搜索符合条件的院校列表"""
        results = []
        for info in self._data["universities"]:
            if keyword and keyword not in info["name"]:
                continue
            if tier and tier not in info.get("tier", ""):
                continue
            if province and province not in info.get("location", ""):
                continue
            results.append(info)
        return sorted(results, key=lambda x: x.get("rank", 999))

    def query_scores(self, province: str, track: str, year: int = 2024) -> List[Dict]:
        """查询某省某科类某年的录取分数线"""
        key = (province, track)
        if key not in self._score_index:
            return []
        year_data = self._score_index[key]
        if year not in year_data:
            available = sorted(year_data.keys(), reverse=True)
            if not available:
                return []
            year = available[0]
        scores = year_data[year]
        result = []
        for s in scores:
            univ = self._univs.get(s["univ_id"], {})
            result.append({
                "university": univ.get("name", s["univ_id"]),
                "univ_id": s["univ_id"],
                "location": univ.get("location", ""),
                "tier": univ.get("tier", ""),
                "type": univ.get("type", ""),
                "year": year,
                "min_score": s["min_score"],
                "min_rank": s["min_rank"],
                "avg_score": s["avg_score"],
                "tags": univ.get("tags", []),
            })
        return result

    def get_recommendations(self, score: int, province: str, track: str, year: int = 2024) -> Dict:
        """基于分数推荐合适的院校（冲稳保策略）"""
        scores = self.query_scores(province, track, year)
        reach = [s for s in scores if score + 5 <= s["min_score"] <= score + 15]
        match = [s for s in scores if score - 5 <= s["min_score"] <= score + 5]
        safety = [s for s in scores if score - 25 <= s["min_score"] <= score - 10]
        return {
            "reach": sorted(reach, key=lambda x: x["min_score"], reverse=True)[:5],
            "match": sorted(match, key=lambda x: x["min_score"], reverse=True)[:5],
            "safety": sorted(safety, key=lambda x: x["min_score"], reverse=True)[:5],
        }

    def get_system_context(self, province: str = "", track: str = "", score: int = 0) -> str:
        """生成用于大模型提示词的院校数据上下文"""
        lines = ["【本地院校数据库参考数据】"]
        if province and track and score:
            lines.append(f"")
            lines.append(f"考生所在省份：{province}，选科：{track}，分数：{score}")
            recs = self.get_recommendations(score, province, track)
            lines.append("")
            lines.append("基于数据匹配的推荐方案：")
            for label, items in [("冲刺院校", recs["reach"]), ("稳妥院校", recs["match"]), ("保底院校", recs["safety"])]:
                if items:
                    lines.append("")
                    lines.append(f"{label}：")
                    for item in items:
                        lines.append(f"  - {item["university"]}（{item["location"]}，{item["tier"]}）去年最低分{item["min_score"]}分，平均分{item["avg_score"]}分，最低位次约{item["min_rank"]}")
        lines.append("")
        lines.append("所有省控线参考：")
        lines.append("  - 本科批（物理类）：各省通常在430-530之间")
        lines.append("  - 本科批（历史类）：各省通常在450-540之间")
        lines.append("  - 特殊类型招生线（一本线参考）：物理类500-540，历史类510-560")
        lines.append("")
        lines.append("【注意】以上数据为往年参考值，实际填报请以省教育考试院公布的当年官方数据为准。")
        return "\n".join(lines)

    def get_all_provinces(self) -> List[str]:
        """获取数据库中有数据的省份列表"""
        return self._data.get("provinces", [])

    def to_json(self) -> str:
        return json.dumps({
            "universities": self.get_all_universities(200),
            "provinces": self.get_all_provinces(),
        }, ensure_ascii=False)


# 数据库单例
db = CollegeDatabase()


if __name__ == "__main__":
    print(f"院校数量: {len(db._data["universities"])}")
    print(f"有录取数据的省份: {", ".join(db.get_all_provinces())}")
    print(f"广东省物理类2024录取数据:")
    for s in db.query_scores("广东", "物理类", 2024)[:5]:
        print(f"  {s["university"]}: 最低{s["min_score"]}分 / 位次{s["min_rank"]}")
    print(f"推荐测试（广东物理类650分）:")
    recs = db.get_recommendations(650, "广东", "物理类")
    for cat in ["reach", "match", "safety"]:
        items = recs[cat]
        if items:
            print(f"  {cat}: {items[0]["university"]} ({items[0]["min_score"]}分)")