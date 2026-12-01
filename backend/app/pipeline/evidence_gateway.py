# 证据网关
import time


class EvidenceGateway:
    def __init__(self, run_id: str, tracer, material_index=None):
        self.run_id = run_id
        self.tracer = tracer
        self.material_index = material_index
        self._ids: dict[tuple[str, str], str] = {}
        self._evidence: dict[str, dict] = {}

    def _remember(self, kind: str, key: str, hit: dict) -> dict:
        index_key = (kind, key)
        evidence_id = self._ids.get(index_key)
        if evidence_id is None:
            evidence_id = f"{self.run_id}:E{len(self._evidence) + 1}"
            self._ids[index_key] = evidence_id
            self._evidence[evidence_id] = {"id": evidence_id, "kind": kind, **hit}
        return self._evidence[evidence_id].copy()

    def get(self, evidence_id: str) -> dict | None:
        evidence = self._evidence.get(evidence_id)
        return evidence.copy() if evidence else None

    def _material_hit(self, hit: dict) -> dict:
        return self._remember("material", hit["_key"], {name: hit[name] for name in ("text", "source", "locator")})

    def preview_material(self) -> list[dict]:
        return [self._material_hit(hit) for hit in self.material_index.preview()] if self.material_index else []

    def search_material(self, agent: str, domain: str, query: str, top_n: int | None = None) -> list[dict]:
        started = time.time()
        hits = self.material_index.search(query, top_n or 8) if self.material_index else []
        evidence = [self._material_hit(hit) for hit in hits]
        self._log_request(agent, domain, query, "material", 0, started, len(evidence))
        return evidence

    async def search_law(self, agent: str, domain: str, query: str, top_n: int | None = None) -> list[dict]:
        items = await self._retrieve_law(agent, domain, query, 0, top_n, raise_on_error=True)
        results = []
        for item in items:
            evidence = {
                "text": item["content"],
                "source": item.get("source_name", "法规资料"),
                "locator": item.get("section") or item.get("article") or "",
                **{field: item[field] for field in ("article", "version", "effective_date", "official_url") if item.get(field)},
            }
            results.append(self._remember("law", item["id"], evidence))
        return results

    async def retrieve(self, agent: str, domain: str, query: str,
                       round_index: int = 0, top_n: int | None = None) -> list[dict]:
        """供原有法规检索调用方使用，维持原返回结构。"""
        return await self._retrieve_law(agent, domain, query, round_index, top_n, raise_on_error=False)

    async def _retrieve_law(self, agent: str, domain: str, query: str, round_index: int,
                            top_n: int | None, *, raise_on_error: bool) -> list[dict]:
        from ..rag import retriever

        started = time.time()
        try:
            items = await retriever.retrieve(domain, query, top_n=top_n)
        except Exception as exc:
            self._log_request(agent, domain, query, "law", round_index, started, 0, str(exc)[:120])
            if raise_on_error:
                raise
            return []
        self._log_request(agent, domain, query, "law", round_index, started, len(items))
        return items

    def _log_request(self, agent: str, domain: str, query: str, kind: str, round_index: int,
                     started: float, returned: int, error: str = "") -> None:
        entry = {
            "agent": agent, "domain": domain, "round": round_index,
            "query": query, "kind": kind, "returned": returned,
            "latency_ms": round((time.time() - started) * 1000, 1),
        }
        if error:
            entry["error"] = error
        self.tracer.log("evidence_request", **entry)
