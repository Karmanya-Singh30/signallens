# Source permissions for automated collection (checked 2026-12-24)

Use assessed: a small number of public posts, by automated tool, one-off, non-commercial, sentiment analysis.
**No site earned "allowed".** Not legal advice. Page quotes came through a fetch/summarising tool; open the URL before relying on exact wording.

| Site | Verdict | Clause or robots line (short quote) | URL | Date read | Comments page path |
|---|---|---|---|---|---|
| AAStocks | **Not allowed** | Terms: "not to reproduce, retransmit, disseminate ... or commercially exploit" without "express written consent"; Chinese: "不得以任何方式複製" (reading: copying is barred even if non-commercial). No bot clause. robots.txt: `User-agent: *` with empty `Disallow:` (does not override the terms) | https://www.aastocks.com/en/stocks/aboutus/disclaimer.aspx ; https://www.aastocks.com/tc/stocks/aboutus/disclaimer.aspx ; https://www.aastocks.com/robots.txt | 2026-12-24 | Not found in searches |
| ETNet | **Not allowed** | 2.2(2): no "手動或自動設備、工具或流程，從服務中進行資料探勘或抓取內容" (no manual or automatic data mining/scraping) without written consent; 2.1(1) excludes AI/ML training from non-commercial use | https://www.etnet.com.hk/www/tc/aboutus/terms.php ; https://www.etnet.com.hk/robots.txt | 2026-12-24 | Not found in searches |
| LIHKG | **Unclear** (treat as not allowed) | Terms not read on this date. An earlier project note recorded that lihkg.com/terms disallows automated fetching; not re-verified. robots.txt returned HTTP 403 | https://lihkg.com/terms ; https://lihkg.com/robots.txt | Attempted 2026-12-24 (robots only), not read | Not checked |
| Moomoo community | **Not allowed** | s.8: must not use "any robot, spider ... or other manual or automatic device to retrieve, index, 'scrape,' 'data mine' or otherwise gather App content"; "App" includes "our website(s)". Moomoo Technologies Inc., updated 2025-12-05; regional terms may differ. robots.txt `Allow: /` does not override | https://www.moomoo.com/terms ; https://www.moomoo.com/robots.txt | 2026-12-24 | `/hant/stock/00700-HK/community` (seen in search results, page not opened) |
| Futu (futunn) | **Not allowed** (our reading; no clause names crawlers) | s.三(三): "不得" ... item 4 "任何非經富途明確授權的第三方工具／服務接入本軟件和相關系統" (unauthorised third-party tools); "本軟件" includes "富途網頁". HK agreement, updated 2024-08-13. robots.txt `User-agent: *` disallows only `/news/content*` | https://www.futunn.com/hk/about/services ; https://www.futunn.com/robots.txt | 2026-12-24 | Not verified |
| Naver finance boards | **Unclear** | Neither robots.txt nor terms could be fetched. Search summaries of secondary sources say Naver bans unauthorised automated collection; not verified | https://finance.naver.com/robots.txt ; https://policy.naver.com/rules/service.html | Attempted 2026-12-24, not read | Not verified |
| Daum Finance boards | **Not allowed** | robots.txt: `User-agent: *` / `Disallow: /` (only named search and preview bots are allowed). Terms not read | https://finance.daum.net/robots.txt | 2026-12-24 | Not verified |

## Open in your browser

- https://lihkg.com/terms and https://lihkg.com/robots.txt
- https://policy.naver.com/rules/service.html and https://finance.naver.com/robots.txt
- A stock quote page on https://www.aastocks.com and https://www.etnet.com.hk, to see whether a per-stock comments page exists (none found by search, which does not prove there is none)

## Ways forward

- Ask the site for written permission (the AAStocks and ETNet clauses quoted above make written consent the exception).
- Or use a dataset or official API whose licence covers this use (see below).

## Substitute candidates (checked 2026-12-24, same caveats)

| Platform | Verdict | Notes |
|---|---|---|
| Bluesky | **Usable, no explicit ML licence** | No restriction found in Terms or Community and Developer Guidelines; ML is not mentioned; privacy policy not read. Official `searchPosts` worked without account or key and accepts `since`. Delete posts on request. Volume thin: 騰訊 15-16 Dec gave 5 posts, 1 about the share price; 삼성전자 hit the test limit of 10, topic unchecked. |
| YouTube comments | Not allowed without approval (our reading) | Policy III.E.4.h bars derived metrics; no date filter on comments. |
| Reddit | Unclear | Terms page blocked; secondary sources say approval is needed: https://redditinc.com/policies/data-api-terms |
| Stocktwits | Unclear, likely no | HTTP 403; a search summary says unapproved extraction is barred: https://stocktwits.com/terms |
| Mastodon | Weak fallback | Terms silent; needs an account, no date filter, no relevant posts found. |
