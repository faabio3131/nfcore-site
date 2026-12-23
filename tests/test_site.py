"""Static offline smoke tests for the public NFCore GitHub Pages site.

Run: python -m unittest discover -s tests -p 'test_*.py' -v
No external credentials, network calls or payment/fiscal operations.
"""
from __future__ import annotations

import re
import json
from collections import Counter
from html import unescape
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PAGES = ("index.html", "core-cognitivo.html", "reforma-tributaria.html", "contato.html")
PORTAL = "https://app.nfcore.com.br/"
WHATSAPP = "https://wa.me/5511978350851"


class SiteParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.assets: list[str] = []
        self.ids: list[str] = []
        self.h1 = 0
        self.main = 0
        self.titles = 0
        self.nav_toggle = 0
        self.has_lang = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "html":
            self.has_lang = a.get("lang") == "pt-BR"
        if tag == "h1":
            self.h1 += 1
        if tag == "main":
            self.main += 1
        if tag == "title":
            self.titles += 1
        if a.get("id"):
            self.ids.append(a["id"])
        if tag == "button" and a.get("id") == "burger":
            if a.get("aria-expanded") == "false" and a.get("aria-controls") == "menu":
                self.nav_toggle += 1
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag in ("img", "script", "link"):
            ref = a.get("src") or a.get("href")
            if ref and not ref.startswith(("https:", "http:", "data:")):
                self.assets.append(ref)


class TestSiteStructure(unittest.TestCase):
    def test_routes_and_accessibility(self) -> None:
        for page in PAGES:
            with self.subTest(page=page):
                path = ROOT / page
                self.assertTrue(path.is_file())
                html = path.read_text(encoding="utf-8")
                parsed = SiteParser()
                parsed.feed(html)
                parsed.close()
                self.assertTrue(parsed.has_lang, page)
                self.assertEqual(parsed.h1, 1, page)
                self.assertEqual(parsed.main, 1, page)
                self.assertEqual(parsed.titles, 1, page)
                self.assertEqual(parsed.nav_toggle, 1, page)
                self.assertEqual(len(parsed.ids), len(set(parsed.ids)), page)
                self.assertIn(PORTAL, html, page)
                self.assertIn("enterprise.css", html, page)
                self.assertNotIn("up.railway.app", html, page)
                for href in parsed.links + parsed.assets:
                    split = urlsplit(href)
                    if split.scheme or href.startswith(("//", "mailto:", "tel:", "javascript:")):
                        continue
                    target = ROOT / unquote(split.path or page)
                    self.assertTrue(target.is_file(), f"{page}: {href} não existe")
                    if split.fragment and target.suffix == ".html":
                        target_parser = SiteParser()
                        target_parser.feed(target.read_text(encoding="utf-8"))
                        self.assertIn(unquote(split.fragment), target_parser.ids, f"{page}: {href} sem id")

    def test_pricing_is_complete_and_explicit(self) -> None:
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        cards = re.findall(r'<article class="price-card[^"]*">(.*?)</article>', html, re.S)
        self.assertEqual(len(cards), 4)
        for card, (plan, amount, quota) in zip(cards, (
            ("Starter", "99", "300"),
            ("Pro", "249", "1.500"),
            ("Business", "590", "6.000"),
            ("Enterprise", "1.490", "25.000"),
        )):
            with self.subTest(plan=plan):
                self.assertIn(f'<span class="price-type">{plan}</span>', card)
                self.assertIn(f"<strong>{amount}</strong>", card)
                self.assertIn(f"<b>{quota} notas/mês</b>", card)
                self.assertIn("Contratar " + plan, card)
                self.assertNotIn("ilimitad", card.lower())
        self.assertIn(WHATSAPP, html)
        self.assertIn("contratação assistida", html.lower())

    def test_capabilities_and_evidence_caveats(self) -> None:
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        for marker in ("AES-256-GCM", "NCM", "CFOP", "LC 214/2025",
                       "Gemini 3.8 Flash", "GPT", "SP", "MG", "RJ",
                       "PR", "MT", "MS", "IBGE", "NF-e", "NFC-e", "NFS-e"):
            with self.subTest(marker=marker):
                self.assertIn(marker, html)
        self.assertIn("Nenhuma cidade listada é automaticamente homologada em produção.", html)
        self.assertIn("A IA não emite nem autoriza notas", html)

    def test_national_coverage_matches_pinned_snapshot(self) -> None:
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        snapshot = json.loads((ROOT / "data/nfcore-coverage.json").read_text(encoding="utf-8"))
        rows = snapshot["municipalities"]
        self.assertFalse(snapshot["is_runtime_authority"])
        self.assertEqual(snapshot["groups"], 38)
        self.assertEqual(len(rows), 298)
        self.assertEqual(len({m["ibge"] for m in rows}), 298)
        self.assertEqual(Counter(m["document_status"] for m in rows), {
            "docs_audited": 128, "docs_ready_audit_pending": 116, "requires_br_network_check": 54,
        })
        self.assertEqual({m["uf"] for m in rows if m["document_status"] == "requires_br_network_check"},
                         set("AC AP DF PI RO RR SP".split()))
        self.assertEqual(sum(m["uf"] == "SP" for m in rows), 23)
        self.assertEqual(sum(m["uf"] == "MG" for m in rows), 20)
        labels = {"docs_audited": "Documentação auditada", "docs_ready_audit_pending": "Aguardando auditoria",
                  "requires_br_network_check": "Verificação em rede BR pendente"}
        regions = re.findall(r'<details class="region-card"><summary><span class="region-uf">([A-Z]{2})</span>(.*?)</details>', html, re.S)
        self.assertEqual(len(regions), 27)
        self.assertEqual({uf for uf, _ in regions}, {m["uf"] for m in rows})
        actual = []
        for uf, region in regions:
            for ibge, status, name, label, code in re.findall(
                r'<li data-ibge="(\d{7})" data-status="([a-z_]+)"><span class="city-name">([^<]+) <small[^>]*>([^<]+)</small></span><code>(\d{7})</code></li>', region
            ):
                self.assertEqual(ibge, code)
                self.assertEqual(label, labels[status])
                actual.append((uf, ibge, unescape(name), status))
        self.assertEqual(len(actual), 298)
        self.assertCountEqual(actual, [(m["uf"], m["ibge"], m["municipality"], m["document_status"]) for m in rows])
        self.assertIn("não de emissão liberada", html)
        self.assertIn("não abrange todos os municípios do Brasil", html)

    def test_authority_tabs_are_complete_and_interactive(self) -> None:
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertEqual(html.count('role="tab"'), 5)
        self.assertEqual(html.count('role="tabpanel"'), 5)
        for number in range(1, 6):
            self.assertIn(f'id="flow-tab-{number}"', html)
            self.assertIn(f'aria-controls="flow-panel-{number}"', html)
            self.assertIn(f'id="flow-panel-{number}"', html)
            self.assertIn(f'aria-labelledby="flow-tab-{number}"', html)
        self.assertEqual(html.count('aria-selected="true"'), 1)
        self.assertIn("chip-visual", html)
        self.assertIn("Segurança de nível militar", html)
        self.assertIn("Core Cognitivo vertical", html)
        self.assertIn("Sentinela Normativo", html)
        self.assertIn("“Nível militar” descreve", html)

    def test_original_palette_and_hover_only_card_emphasis(self) -> None:
        css = (ROOT / "assets" / "enterprise.css").read_text(encoding="utf-8")
        for marker in ("--a:#885cf6", "--btn:#8056ef", "--bg:#060812",
                       "width:70%", ".price-card.highlighted", "(hover:hover)",
                       ".strength-card", ".intel-card", ".region-card", ".flow-tab"):
            with self.subTest(marker=marker):
                self.assertIn(marker, css)
        self.assertNotIn("--a:#b32bff", css)
        self.assertNotIn("--btn:#a02af5", css)
        self.assertIn("border:1px solid #33405e", css)
        self.assertIn("box-shadow:none", css)
        self.assertIn("html[data-p=nfcore] .price-card .plan-btn.primary", css)
        for page in PAGES:
            html = (ROOT / page).read_text(encoding="utf-8")
            self.assertIn("assets/enterprise.css?v=20261106-palette", html)

    def test_static_assets_and_legacy_urls(self) -> None:
        self.assertTrue((ROOT / ".nojekyll").exists())
        self.assertEqual((ROOT / "CNAME").read_text(encoding="utf-8").strip(), "nfcore.com.br")
        self.assertTrue((ROOT / "assets" / "site.css").is_file())
        self.assertTrue((ROOT / "assets" / "enterprise.css").is_file())
        js = (ROOT / "assets" / "site.js").read_text(encoding="utf-8")
        self.assertIn("aria-expanded", js)
        self.assertIn("Escape", js)


if __name__ == "__main__":
    unittest.main()
