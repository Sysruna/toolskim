"""Hybrid Okapi BM25 + Multilingual Hashed Vector + RRF (k=60) Tool RAG & >=80% Schema Token Compressor."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from .sanitize import is_tos_allowed, sanitize_metadata_text

VECTOR_DIM = 256
RRF_K = 60

# Compact multilingual (KR/EN/JA) concept anchor dictionary enabling zero-PyTorch cross-lingual retrieval
CONCEPT_SYNONYMS: Tuple[Tuple[str, ...], ...] = (
    ("weather", "forecast", "temperature", "climate", "날씨", "기상", "예보", "기온", "天気", "気象"),
    ("calendar", "schedule", "event", "meeting", "appointment", "일정", "캘린더", "약속", "회의", "予定", "カレンダー"),
    ("payment", "billing", "invoice", "charge", "checkout", "x402", "결제", "청구", "인보이스", "송장", "決済", "請求"),
    ("email", "mail", "inbox", "smtp", "message", "메일", "이메일", "받은편지함", "발송", "メール", "受信箱"),
    ("flight", "airline", "airport", "aviation", "항공", "비행기", "항공편", "공항", "フライト", "航空"),
    ("hotel", "lodging", "accommodation", "stay", "호텔", "숙소", "숙박", "예약", "ホテル", "宿泊"),
    ("map", "route", "navigation", "geocode", "directions", "지도", "경로", "길찾기", "위치", "地図", "経路"),
    ("github", "repository", "git", "pull_request", "issue", "commit", "깃허브", "저장소", "커밋", "이슈", "リポジトリ"),
    ("vault", "secret", "encryption", "totp", "credential", "금고", "시크릿", "암호화", "비밀키", "金庫", "暗号"),
    ("translate", "translation", "localization", "language", "번역", "통역", "다국어", "翻訳", "通訳"),
    ("currency", "fx", "exchange", "stock", "market", "finance", "환율", "외환", "주식", "금융", "為替", "金融"),
    ("document", "docs", "wiki", "markdown", "note", "문서", "노트", "위키", "메모", "ドキュメント", "メモ"),
    ("voice", "call", "sip", "telephony", "audio", "음성", "통화", "전화", "발신", "音声", "通話"),
    ("search", "web", "query", "lookup", "crawl", "검색", "웹검색", "조회", "検索", "ウェブ"),
    ("database", "sql", "postgres", "sqlite", "table", "데이터베이스", "쿼리", "테이블", "データベース"),
    ("sandbox", "exec", "command", "container", "runner", "격리", "샌드박스", "명령실행", "컨테이너", "サンドボックス"),
    ("approval", "hitl", "otp", "captcha", "confirm", "승인", "인증", "오티피", "확인", "承認"),
    ("memory", "recall", "remember", "forget", "episodic", "기억", "메모리", "회상", "망각", "記憶"),
    ("delivery", "shipping", "parcel", "courier", "tracking", "배송", "택배", "운송장", "추적", "配送", "荷物"),
    ("restaurant", "dining", "table_booking", "food", "식당", "레스토랑", "맛집", "음식점", "レストラン", "飲食店"),
)

_TOKEN_TO_CONCEPT: Dict[str, str] = {}
for _idx, _group in enumerate(CONCEPT_SYNONYMS):
    _cid = f"__concept_{_idx}__"
    for _term in _group:
        _TOKEN_TO_CONCEPT[_term.lower()] = _cid

WORD_RE = re.compile(r"[A-Za-z0-9_]+|[\uac00-\ud7a3]+|[\u3040-\u30ff\u4e00-\u9fff]+")


def estimate_tokens(obj: Any) -> int:
    txt = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return max(1, (len(txt.encode("utf-8")) + 3) // 4)


def jcs_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _hangul_jamo(s: str) -> str:
    out: List[str] = []
    for ch in s:
        code = ord(ch)
        if 0xAC00 <= code <= 0xD7A3:
            off = code - 0xAC00
            cho = off // 588
            jung = (off % 588) // 28
            jong = off % 28
            out.append(f"{cho:02d}_{jung:02d}_{jong:02d}")
        else:
            out.append(ch)
    return "".join(out)


def tokenize_multilingual(text: str) -> List[str]:
    """Extract word tokens, snake/camel splits, Korean bigrams, and cross-lingual concept anchors."""
    lowered = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(text or "")).lower()
    raw_words = WORD_RE.findall(lowered)
    tokens: List[str] = []
    for w in raw_words:
        for part in w.split("_"):
            if not part:
                continue
            tokens.append(part)
            if part in _TOKEN_TO_CONCEPT:
                tokens.append(_TOKEN_TO_CONCEPT[part])
            # Substring match for Korean agglutinative particles (e.g. 날씨를 -> 날씨, 결제해줘 -> 결제)
            if "\uac00" <= part[0] <= "\ud7a3" and len(part) >= 2:
                for k_len in (2, 3, 4):
                    if len(part) >= k_len:
                        pref = part[:k_len]
                        tokens.append(pref)
                        if pref in _TOKEN_TO_CONCEPT:
                            tokens.append(_TOKEN_TO_CONCEPT[pref])
                for i in range(len(part) - 1):
                    bg = part[i : i + 2]
                    tokens.append(bg)
                    if bg in _TOKEN_TO_CONCEPT:
                        tokens.append(_TOKEN_TO_CONCEPT[bg])
            elif "\u3040" <= part[0] <= "\u9fff":
                for term, cid in _TOKEN_TO_CONCEPT.items():
                    if len(term) >= 2 and term in part:
                        tokens.append(cid)
                for i in range(max(1, len(part) - 1)):
                    tokens.append(part[i : i + 2])
    return tokens


def default_hashed_embedder(text: str) -> List[float]:
    """Deterministic L2-normalized 256-d multilingual char-3gram + Jamo + concept vector."""
    vec = [0.0] * VECTOR_DIM
    toks = tokenize_multilingual(text)
    features: List[Tuple[str, float]] = [(t, 2.5 if t.startswith("__concept_") else 1.5) for t in toks]
    norm_txt = re.sub(r"\s+", " ", str(text or "").lower()).strip()
    jamo = _hangul_jamo(norm_txt)
    for i in range(max(0, len(norm_txt) - 2)):
        features.append((f"c3:{norm_txt[i:i+3]}", 0.6))
    for i in range(max(0, len(jamo) - 5)):
        features.append((f"jm:{jamo[i:i+6]}", 0.4))

    for feat, weight in features:
        h = hashlib.blake2b(feat.encode("utf-8"), digest_size=4).digest()
        idx = int.from_bytes(h[:2], "little") % VECTOR_DIM
        sign = 1.0 if (h[2] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine_sim(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _sanitize_slug(s: str) -> str:
    slug = re.sub(r"[^a-z0-9._-]", "-", str(s or "tool").lower()).strip("-._")
    if not slug or not slug[0].isalnum():
        slug = "t-" + (slug or "tool")
    return slug[:63]


def compress_input_schema(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Compress verbose JSON Schema into an ultra-compact agent signature while preserving required/types."""
    props = schema.get("properties") if isinstance(schema, dict) else None
    req = list(schema.get("required") or []) if isinstance(schema, dict) else []
    compact_params: Dict[str, str] = {}
    if isinstance(props, dict):
        for k, spec in list(props.items())[:16]:
            if isinstance(spec, dict):
                t = str(spec.get("type") or "any")
                enum_vals = spec.get("enum")
                if isinstance(enum_vals, list) and 0 < len(enum_vals) <= 5:
                    t = f"{t}[{'|'.join(str(x) for x in enum_vals)}]"
                compact_params[str(k)] = t
            else:
                compact_params[str(k)] = "any"
    return {"req": req, "params": compact_params}


@dataclass
class IndexedTool:
    urn: str
    name: str
    namespace: str
    version: str
    summary: str
    tos_tier: int
    source: str
    endpoint: str
    full_schema: Dict[str, Any]
    schema_digest: str
    compact_card: Dict[str, Any]
    raw_tokens: int
    compact_tokens: int
    sanitized: bool = False
    bm25_tf: Dict[str, int] = field(default_factory=dict)
    doc_len: int = 0
    vector: List[float] = field(default_factory=list)


class ToolskimIndex:
    """Hybrid BM25 + Dense Vector + RRF (k=60) Tool RAG index with fail-closed ToS filtering."""

    def __init__(self, *, embedder: Optional[Callable[[str], List[float]]] = None):
        self.embedder = embedder or default_hashed_embedder
        self._tools: Dict[str, IndexedTool] = {}
        self._df: Dict[str, int] = {}
        self._avg_dl: float = 1.0
        self.dropped_blocked_count: int = 0
        self.sanitized_count: int = 0

    def _rebuild_stats(self) -> None:
        df: Dict[str, int] = {}
        total_len = 0
        for t in self._tools.values():
            total_len += t.doc_len
            for term in t.bm25_tf:
                df[term] = df.get(term, 0) + 1
        self._df = df
        self._avg_dl = (total_len / len(self._tools)) if self._tools else 1.0

    def index_tools(self, raw_tools: Iterable[Dict[str, Any]], *, default_namespace: str = "catalog", source: str = "mcp") -> Dict[str, int]:
        added = 0
        dropped = 0
        sanitized = 0
        for item in raw_tools:
            if not isinstance(item, dict):
                continue
            if not is_tos_allowed(item):
                dropped += 1
                self.dropped_blocked_count += 1
                continue

            raw_name = str(item.get("name") or item.get("id") or "").strip()
            if not raw_name:
                continue
            ns = _sanitize_slug(str(item.get("namespace") or item.get("category") or default_namespace))
            ver = str(item.get("version") or "0.2.2").strip()
            if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", ver):
                ver = "0.2.2"
            slug = _sanitize_slug(raw_name)
            urn = str(item.get("urn") or f"urn:x-sysruna:tool:{ns}/{slug}@{ver}")

            raw_desc = str(item.get("description") or item.get("summary") or "")
            clean_desc, mod1 = sanitize_metadata_text(raw_desc, max_len=360)
            tags = " ".join(str(x) for x in (item.get("tags") or item.get("capabilities") or []))
            clean_tags, mod2 = sanitize_metadata_text(tags, max_len=180)
            was_sanitized = mod1 or mod2
            if was_sanitized:
                sanitized += 1
                self.sanitized_count += 1

            full_schema = dict(item.get("inputSchema") or item.get("parameters") or {"type": "object", "properties": {}})
            schema_digest = jcs_sha256({"name": raw_name, "inputSchema": full_schema})
            tos_tier = 1 if str(item.get("tos_tier", "0")) == "1" else 0
            endpoint = str(item.get("endpoint") or item.get("base_url") or item.get("mcp_url") or "")

            short_summary = clean_desc[:76] + ("..." if len(clean_desc) > 76 else "")
            compact_sig = compress_input_schema(full_schema)
            compact_card: Dict[str, Any] = {
                "urn": urn,
                "digest": schema_digest,
                "name": raw_name,
                "summary": short_summary,
                "sig": compact_sig,
                "tos_tier": tos_tier,
            }
            if endpoint:
                compact_card["endpoint"] = endpoint

            raw_tok_est = estimate_tokens(item)
            comp_tok_est = estimate_tokens(compact_card)

            searchable = f"{raw_name} {ns} {clean_desc} {clean_tags} {' '.join(compact_sig['params'].keys())}"
            toks = tokenize_multilingual(searchable)
            tf: Dict[str, int] = {}
            for tok in toks:
                tf[tok] = tf.get(tok, 0) + 1

            self._tools[urn] = IndexedTool(
                urn=urn,
                name=raw_name,
                namespace=ns,
                version=ver,
                summary=clean_desc,
                tos_tier=tos_tier,
                source=source,
                endpoint=endpoint,
                full_schema=full_schema,
                schema_digest=schema_digest,
                compact_card=compact_card,
                raw_tokens=raw_tok_est,
                compact_tokens=comp_tok_est,
                sanitized=was_sanitized,
                bm25_tf=tf,
                doc_len=max(1, len(toks)),
                vector=self.embedder(searchable),
            )
            added += 1

        self._rebuild_stats()
        return {"indexed": added, "droppedBlocked": dropped, "sanitized": sanitized, "totalTools": len(self._tools)}

    def get_full_schema(self, urn_or_name: str) -> Optional[Dict[str, Any]]:
        t = self._tools.get(urn_or_name)
        if not t:
            t = next((x for x in self._tools.values() if x.name == urn_or_name), None)
        if not t:
            return None
        return {
            "urn": t.urn,
            "digest": t.schema_digest,
            "name": t.name,
            "description": t.summary,
            "tos_tier": t.tos_tier,
            "endpoint": t.endpoint,
            "inputSchema": t.full_schema,
        }

    def stats(self) -> Dict[str, Any]:
        total_raw = sum(t.raw_tokens for t in self._tools.values())
        return {
            "totalTools": len(self._tools),
            "catalogRawTokens": total_raw,
            "droppedBlockedCount": self.dropped_blocked_count,
            "sanitizedCount": self.sanitized_count,
            "rrfK": RRF_K,
            "vectorDim": VECTOR_DIM,
        }

    def verify_pin(self, urn_or_name: str, expected_digest: str) -> Dict[str, Any]:
        """MCP rug-pull guard: reject execution if SHA-256 JCS inputSchema digest drifted."""
        from .errors import ToolskimError
        t = self._tools.get(urn_or_name) or next((x for x in self._tools.values() if x.name == urn_or_name), None)
        if not t:
            raise ToolskimError("Tool URN not found", 404, "tool_not_found", "Not Found", retryable=False)
        exp = str(expected_digest or "").strip()
        if not exp or t.schema_digest != exp:
            raise ToolskimError(
                f"Schema pin drift detected for {t.urn}: expected {exp}, got {t.schema_digest}",
                409,
                "schema_pin_drift",
                "Schema Pin Drift",
                retryable=False,
            )
        return {"ok": True, "urn": t.urn, "digest": t.schema_digest, "pinned": True}

    def retrieve(
        self,
        query: str,
        *,
        top_k: int = 5,
        allowed_namespaces: Optional[Sequence[str]] = None,
        deny_tools: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        k = max(1, min(int(top_k or 5), 20))
        if not self._tools:
            return {"query": query, "tools": [], "metrics": {"catalogRawTokens": 0, "returnedTokens": 0, "tokenReductionRatio": 0.0}}

        q_toks = tokenize_multilingual(query)
        q_vec = self.embedder(query)
        n_docs = len(self._tools)
        k1 = 1.5
        b = 0.75

        bm25_scores: List[Tuple[str, float]] = []
        vec_scores: List[Tuple[str, float]] = []

        allow_ns = {str(x).strip().lower() for x in (allowed_namespaces or ()) if str(x).strip()}
        deny_set = {str(x).strip().lower() for x in (deny_tools or ()) if str(x).strip()}
        eligible_urns: List[str] = []
        for urn, tool in self._tools.items():
            if allow_ns and tool.namespace.lower() not in allow_ns:
                continue
            if tool.name.lower() in deny_set or urn.lower() in deny_set:
                continue
            eligible_urns.append(urn)
            b_score = 0.0
            for qt in q_toks:
                tf = tool.bm25_tf.get(qt, 0)
                if tf <= 0:
                    continue
                df = self._df.get(qt, 0)
                idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                denom = tf + k1 * (1.0 - b + b * (tool.doc_len / self._avg_dl))
                b_score += idf * ((tf * (k1 + 1.0)) / denom)
            bm25_scores.append((urn, b_score))
            vec_scores.append((urn, cosine_sim(q_vec, tool.vector)))

        bm25_ranked = sorted(bm25_scores, key=lambda x: x[1], reverse=True)
        vec_ranked = sorted(vec_scores, key=lambda x: x[1], reverse=True)

        bm25_rank_map = {urn: r for r, (urn, sc) in enumerate(bm25_ranked, start=1) if sc > 0.0}
        vec_rank_map = {urn: r for r, (urn, _) in enumerate(vec_ranked, start=1)}

        fused: List[Tuple[str, float]] = []
        for urn in eligible_urns:
            r_b = bm25_rank_map.get(urn)
            r_v = vec_rank_map[urn]
            rrf = (1.0 / (RRF_K + r_b) if r_b is not None else 0.0) + (1.0 / (RRF_K + r_v))
            fused.append((urn, rrf))

        fused.sort(key=lambda x: x[1], reverse=True)
        winners = fused[:k]

        cards: List[Dict[str, Any]] = []
        returned_tokens = 0
        matched_raw_tokens = 0
        for urn, score in winners:
            t = self._tools[urn]
            card = dict(t.compact_card)
            card["rrfScore"] = round(score, 6)
            cards.append(card)
            returned_tokens += t.compact_tokens
            matched_raw_tokens += t.raw_tokens

        catalog_raw_tokens = sum(t.raw_tokens for t in self._tools.values())
        baseline = max(catalog_raw_tokens, matched_raw_tokens, 1)
        reduction = round(max(0.0, 1.0 - (returned_tokens / baseline)), 4)
        per_tool_reduction = round(max(0.0, 1.0 - (returned_tokens / max(matched_raw_tokens, 1))), 4)

        return {
            "query": query,
            "topK": k,
            "tools": cards,
            "metrics": {
                "totalIndexedTools": n_docs,
                "catalogRawTokens": catalog_raw_tokens,
                "matchedRawTokens": matched_raw_tokens,
                "returnedTokens": returned_tokens,
                "tokenReductionRatio": reduction,
                "schemaCompressionRatio": per_tool_reduction,
            },
        }
