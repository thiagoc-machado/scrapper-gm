import asyncio
import logging
import random
import re
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import parse_qs, quote, unquote, urljoin, urlparse

from playwright.async_api import Page, async_playwright

logger = logging.getLogger(__name__)


class GoogleMapsScraper:
    def __init__(self, headless: bool = True, timeout: int = 30000):
        self.headless = headless
        self.timeout = timeout
        self.user_agents = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
        ]

    def _emit(self, log_callback: Optional[Callable[[str], None]], message: str) -> None:
        if log_callback:
            try:
                log_callback(message)
            except Exception:
                pass

    def _normalize_phone(self, value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        cleaned = re.sub(r"[^0-9+()\-\s]", "", value)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned or None

    def _normalize_website_url(self, value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        if value.startswith("/url?"):
            parsed = urlparse(value)
            params = parse_qs(parsed.query)
            if "q" in params and params["q"]:
                value = unquote(params["q"][0])
        if value.startswith("//"):
            value = f"https:{value}"
        if value.startswith("/"):
            value = urljoin("https://www.google.com", value)
        return value

    async def scrape_estabelecimentos(
        self,
        palavra_chave: str,
        cidade: str,
        comunidade: str,
        pais: str = "España",
        max_resultados: int = 30,
        log_callback: Optional[Callable[[str], None]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Scrape Google Maps usando a busca inicial para coletar URLs e depois
        abrir cada ficha diretamente.
        """
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=self.headless,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                ],
            )
            context = await browser.new_context(
                user_agent=random.choice(self.user_agents),
                locale="pt-BR",
                viewport={"width": 1440, "height": 1100},
                geolocation={"latitude": 39.4699, "longitude": -0.3763},
                permissions=["geolocation"],
            )
            page = await context.new_page()

            try:
                busca = f"{palavra_chave} {cidade}, {comunidade}, {pais}"
                search_url = f"https://www.google.com/maps/search/?api=1&query={quote(busca)}&hl=es&gl=es"
                self._emit(log_callback, f"Abrindo Maps: {search_url}")
                await page.goto(search_url, wait_until="domcontentloaded", timeout=self.timeout)
                await self._accept_consent_if_present(page, log_callback=log_callback)
                self._emit(log_callback, f"Página carregada: {page.url}")
                self._emit(log_callback, f"Título: {await page.title()}")
                await self._wait_for_results_load(page)
                self._emit(log_callback, "Aguardando resultados renderizarem")

                place_urls = await self._collect_place_urls(page, max_resultados, log_callback=log_callback)
                self._emit(log_callback, f"URLs capturadas: {len(place_urls)}")

                if not place_urls:
                    self._emit(log_callback, "Sem URLs no primeiro caminho. Tentando busca via caixa do Maps.")
                    await page.goto("https://www.google.com/maps?hl=es&gl=es", wait_until="domcontentloaded", timeout=self.timeout)
                    await page.wait_for_timeout(2000)
                    await self._search_via_box(page, busca, log_callback=log_callback)
                    place_urls = await self._collect_place_urls(page, max_resultados, log_callback=log_callback)
                    self._emit(log_callback, f"URLs capturadas após fallback: {len(place_urls)}")

                if not place_urls:
                    self._emit(
                        log_callback,
                        (
                            "Nenhum resultado foi capturado. "
                            f"busca={palavra_chave} cidade={cidade} comunidade={comunidade}"
                        ),
                    )
                    self._emit(
                        log_callback,
                        f"Estado final da página: url={page.url} title={await page.title()}",
                    )
                    feed_count = await page.locator('div[role="feed"]').count()
                    card_count = await page.locator('a.hfpxzc').count()
                    place_count = await page.locator('a[href*="/maps/place/"]').count()
                    self._emit(
                        log_callback,
                        f"Contagem de seletores: feed={feed_count} cards={card_count} place_links={place_count}",
                    )
                    snippet = await page.locator("body").inner_text()
                    self._emit(log_callback, f"Snippet da página: {snippet[:500]}")
                    logger.warning(
                        "Nenhum resultado encontrado para busca=%s cidade=%s comunidade=%s",
                        palavra_chave,
                        cidade,
                        comunidade,
                    )
                    return []

                estabelecimentos: List[Dict[str, Any]] = []
                for place_url in place_urls:
                    try:
                        await page.goto(place_url, wait_until="domcontentloaded", timeout=self.timeout)
                        await page.wait_for_timeout(1800)

                        info = await self._extract_detalhes(
                            page=page,
                            context=context,
                            palavra_chave=palavra_chave,
                            cidade=cidade,
                            comunidade=comunidade,
                            pais=pais,
                            source_url=place_url,
                            log_callback=log_callback,
                        )
                        if info and info.get("nome"):
                            estabelecimentos.append(info)
                            self._emit(log_callback, f"Capturado: {info.get('nome')}")

                        await page.wait_for_timeout(random.randint(300, 900))
                    except Exception as exc:
                        self._emit(log_callback, f"Falha ao extrair {place_url}: {exc}")
                        logger.warning("Falha ao extrair %s: %s", place_url, exc)

                return estabelecimentos
            except Exception as exc:
                self._emit(log_callback, f"Erro no scraping: {exc}")
                logger.error("Erro no scraping: %s", exc)
                return []
            finally:
                await context.close()
                await browser.close()

    async def _wait_for_results_load(self, page: Page) -> None:
        """
        Aguarda o Maps renderizar a lista de resultados.
        """
        selectors = [
            'div[role="feed"]',
            'a.hfpxzc',
            'a[href*="/maps/place/"]',
        ]

        for _ in range(12):
            for selector in selectors:
                try:
                    if await page.locator(selector).count():
                        await page.wait_for_timeout(1200)
                        return
                except Exception:
                    continue

            await page.mouse.wheel(0, 1200)
            await page.wait_for_timeout(1000)

    async def _accept_consent_if_present(
        self,
        page: Page,
        log_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        """
        Tenta fechar a tela de consentimento do Google quando ela aparece.
        """
        if "consent.google.com" not in page.url:
            return

        self._emit(log_callback, "Tela de consentimento detectada, tentando aceitar")
        selectors = [
            'button:has-text("Aceptar todo")',
            'button:has-text("Acepto")',
            'button:has-text("I agree")',
            'button:has-text("Accept all")',
            'form[action*="consent"] button',
            'input[type="submit"]',
        ]

        for selector in selectors:
            try:
                locator = page.locator(selector).first
                if await locator.count():
                    await locator.click(timeout=3000)
                    await page.wait_for_load_state("domcontentloaded", timeout=self.timeout)
                    await page.wait_for_timeout(2000)
                    self._emit(log_callback, f"Consentimento aceito via {selector}")
                    return
            except Exception as exc:
                self._emit(log_callback, f"Falha ao aceitar consentimento com {selector}: {exc}")

        self._emit(log_callback, "Não foi possível aceitar o consentimento")

    async def _search_via_box(
        self,
        page: Page,
        query: str,
        log_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        """
        Usa o campo de busca do Maps, que costuma ser mais estável do que a URL.
        """
        try:
            input_selector = 'input#searchboxinput'
            if await page.locator(input_selector).count():
                await page.locator(input_selector).fill(query)
                await page.keyboard.press("Enter")
                self._emit(log_callback, f"Busca digitada na caixa: {query}")
                await self._wait_for_results_load(page)
            else:
                self._emit(log_callback, "Campo searchboxinput não encontrado")
        except Exception as exc:
            self._emit(log_callback, f"Falha no fallback via caixa: {exc}")

    async def _collect_place_urls(
        self,
        page: Page,
        max_resultados: int,
        log_callback: Optional[Callable[[str], None]] = None,
    ) -> List[str]:
        """
        Coleta URLs dos resultados da busca.
        """
        urls: List[str] = []
        selectors = [
            'a.hfpxzc',
            'a[href*="/maps/place/"]',
            'a[href*="google.com/maps/place"]',
        ]

        for _ in range(10):
            try:
                hrefs: List[str] = []
                for selector in selectors:
                    locator = page.locator(selector)
                    count = await locator.count()
                    self._emit(log_callback, f"Selector {selector}: {count}")
                    if count:
                        values = await locator.evaluate_all(
                            """els => els
                                .map(el => el.href || el.getAttribute('href'))
                                .filter(Boolean)"""
                        )
                        hrefs.extend(values)

                for href in hrefs:
                    normalized = href if href.startswith("http") else urljoin("https://www.google.com", href)
                    if "/maps/place/" not in normalized:
                        continue
                    if normalized not in urls:
                        urls.append(normalized)
                    if len(urls) >= max_resultados:
                        return urls

                feed = page.locator('div[role="feed"]')
                if await feed.count():
                    await feed.evaluate("(el) => { el.scrollBy(0, el.scrollHeight); }")
                else:
                    await page.mouse.wheel(0, 1600)

                await page.wait_for_timeout(1200)
            except Exception as exc:
                self._emit(log_callback, f"Erro ao coletar URLs: {exc}")
                logger.debug("Erro ao coletar URLs: %s", exc)

        return urls[:max_resultados]

    async def _text_from_any(self, page: Page, selectors: List[str]) -> Optional[str]:
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                if await locator.count():
                    text = await locator.text_content()
                    if text:
                        cleaned = " ".join(text.split())
                        if cleaned:
                            return cleaned
            except Exception:
                continue
        return None

    async def _text_or_label_from_any(self, page: Page, selectors: List[str]) -> Optional[str]:
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                if await locator.count():
                    for getter in ("text_content", "inner_text"):
                        try:
                            value = await getattr(locator, getter)()
                            if value:
                                cleaned = " ".join(value.split())
                                if cleaned:
                                    return cleaned
                        except Exception:
                            continue
                    for attr in ("aria-label", "title", "data-tooltip"):
                        value = await locator.get_attribute(attr)
                        if value:
                            cleaned = " ".join(value.split())
                            if cleaned:
                                return cleaned
            except Exception:
                continue
        return None

    async def _attr_from_any(self, page: Page, selectors: List[str], attr: str) -> Optional[str]:
        for selector in selectors:
            try:
                locator = page.locator(selector).first
                if await locator.count():
                    value = await locator.get_attribute(attr)
                    if value:
                        return value
            except Exception:
                continue
        return None

    async def _extract_emails_from_website(
        self,
        context,
        website_url: Optional[str],
        log_callback: Optional[Callable[[str], None]] = None,
    ) -> Optional[str]:
        if not website_url:
            return None
        if "google.com" in website_url or "maps.google" in website_url:
            return None

        self._emit(log_callback, f"Tentando extrair email do site: {website_url}")
        website_page = await context.new_page()
        try:
            await website_page.goto(
                website_url,
                wait_until="domcontentloaded",
                timeout=min(self.timeout, 20000),
            )
            await website_page.wait_for_timeout(1200)

            candidates: List[str] = []

            try:
                mailtos = await website_page.locator('a[href^="mailto:"]').evaluate_all(
                    """els => els.map(el => el.getAttribute('href') || '').filter(Boolean)"""
                )
                candidates.extend(mailtos)
            except Exception:
                pass

            try:
                body_text = await website_page.locator("body").inner_text(timeout=5000)
                if body_text:
                    candidates.extend(
                        re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", body_text)
                    )
            except Exception:
                pass

            try:
                hrefs = await website_page.locator("a[href]").evaluate_all(
                    """els => els.map(el => el.href || '').filter(Boolean)"""
                )
                for href in hrefs:
                    candidates.extend(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", href))
            except Exception:
                pass

            for raw in candidates:
                email = raw.replace("mailto:", "").split("?")[0].strip()
                if re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", email):
                    self._emit(log_callback, f"Email encontrado no site: {email}")
                    return email
        except Exception as exc:
            self._emit(log_callback, f"Falha ao extrair email do site: {exc}")
        finally:
            await website_page.close()

        return None

    def _extract_rating_and_reviews(self, text: Optional[str]) -> tuple[Optional[float], Optional[int]]:
        if not text:
            return None, None

        rating = None
        reviews = None

        rating_match = re.search(r"(\d+(?:[.,]\d+)?)", text)
        if rating_match:
            try:
                rating = float(rating_match.group(1).replace(",", "."))
            except ValueError:
                rating = None

        reviews_match = re.search(r"(\d[\d.,]*)", text.split("reviews")[-1] if "reviews" in text.lower() else text)
        if reviews_match:
            try:
                reviews = int(reviews_match.group(1).replace(".", "").replace(",", ""))
            except ValueError:
                reviews = None

        return rating, reviews

    def _extract_rating_from_text(self, text: Optional[str]) -> Optional[float]:
        if not text:
            return None
        match = re.search(r"(\d+(?:[.,]\d+)?)", text)
        if not match:
            return None
        try:
            return float(match.group(1).replace(",", "."))
        except ValueError:
            return None

    async def _extract_detalhes(
        self,
        page: Page,
        context,
        palavra_chave: str,
        cidade: str,
        comunidade: str,
        pais: str,
        source_url: str,
        log_callback: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        """
        Extrai detalhes completos do estabelecimento.
        """
        try:
            await page.wait_for_timeout(1200)
            self._emit(log_callback, f"Extraindo detalhes de {source_url}")

            info: Dict[str, Any] = {
                "palavra_chave": palavra_chave,
                "cidade": cidade,
                "comunidade": comunidade,
                "pais": pais,
                "nome": None,
                "telefone": None,
                "endereco": None,
                "website": None,
                "email": None,
                "horario": None,
                "rating": None,
                "reviews": None,
                "tipo": None,
                "latitude": None,
                "longitude": None,
                "google_maps_url": source_url,
                "observacoes": None,
            }

            info["nome"] = await self._text_from_any(page, ["h1.DUwDvf", "h1"])
            self._emit(log_callback, f"Nome detectado: {info['nome']}")

            rating_text = await self._text_or_label_from_any(
                page,
                [
                    'div.F7nice',
                    'span.F7nice',
                    'button[aria-label*="stars"]',
                    'div[aria-label*="stars"]',
                    'span[aria-label*="stars"]',
                    'button[aria-label*="estrellas"]',
                    'div[aria-label*="estrellas"]',
                    'span[aria-label*="estrellas"]',
                    '[aria-label*="stars"]',
                ],
            )
            rating, reviews = self._extract_rating_and_reviews(rating_text)
            if rating is None:
                rating = self._extract_rating_from_text(
                    await self._text_or_label_from_any(
                        page,
                        [
                            'div.F7nice',
                            'button[aria-label*="stars"]',
                            'button[aria-label*="estrellas"]',
                        ],
                    )
                )
            info["rating"] = rating
            info["reviews"] = reviews

            info["telefone"] = self._normalize_phone(
                await self._text_or_label_from_any(
                page,
                [
                    'button[data-item-id*="phone"]',
                    'button[data-item-id="phone"]',
                    'a[data-item-id*="phone"]',
                    'button[aria-label*="Telefone"]',
                    'button[aria-label*="Teléfono"]',
                    'button[aria-label*="phone"]',
                    'a[aria-label*="phone"]',
                    'a[aria-label*="Teléfono"]',
                    '[data-tooltip*="phone"]',
                    '[data-tooltip*="phone number"]',
                ],
                )
            )

            info["endereco"] = await self._text_from_any(
                page,
                [
                    'button[data-item-id="address"]',
                    'button[aria-label*="Endereço"]',
                    'button[aria-label*="address"]',
                    '[data-tooltip*="address"]',
                ],
            )

            info["website"] = self._normalize_website_url(
                await self._attr_from_any(
                page,
                [
                    'a[data-item-id="authority"]',
                    'a[aria-label*="Website"]',
                    'a[aria-label*="website"]',
                    '[data-tooltip*="website"]',
                ],
                "href",
                )
            )

            info["horario"] = await self._text_or_label_from_any(
                page,
                [
                    'button[data-item-id*="hours"]',
                    'button[data-item-id*="hour"]',
                    'button[aria-label*="Horário"]',
                    'button[aria-label*="Horario"]',
                    'button[aria-label*="Horario de apertura"]',
                    'button[aria-label*="hours"]',
                    'button[aria-label*="opening hours"]',
                    '[data-tooltip*="hours"]',
                ],
            )

            info["email"] = await self._extract_emails_from_website(
                context=context,
                website_url=info["website"],
                log_callback=log_callback,
            )

            if "/@" in page.url:
                try:
                    match = re.search(r"/@([-\d.]+),([-\d.]+)", page.url)
                    if match:
                        info["latitude"] = float(match.group(1))
                        info["longitude"] = float(match.group(2))
                except Exception:
                    pass

            if not info["nome"]:
                self._emit(log_callback, "Ficha sem nome, descartando")
                return None

            return info
        except Exception as exc:
            logger.error("Erro ao extrair detalhes: %s", exc)
            return None

    async def scrape_simples(
        self,
        palavra_chave: str,
        cidade: str,
        comunidade: str,
        pais: str = "España",
        log_callback: Optional[Callable[[str], None]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Versão simplificada.
        """
        self._emit(log_callback, f"Iniciando scraping simples: {palavra_chave} em {cidade}")
        logger.info("Iniciando scraping simples: %s em %s", palavra_chave, cidade)
        try:
            return await self.scrape_estabelecimentos(
                palavra_chave=palavra_chave,
                cidade=cidade,
                comunidade=comunidade,
                pais=pais,
                max_resultados=30,
                log_callback=log_callback,
            )
        except Exception as exc:
            self._emit(log_callback, f"Erro no scraping simples: {exc}")
            logger.error("Erro no scraping simples: %s", exc)
            return []
