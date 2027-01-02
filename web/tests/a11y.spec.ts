import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

// Every page kind, checked with axe. Serious and critical findings fail the build.
const routes = [
  '/',
  '/map/',
  '/updates/',
  '/checks/',
  '/sites/',
  '/sites/newby-island/',
  '/sites/kiefer/',
  '/methods/',
  '/methods/cloud-model/',
  '/how-to-read/',
  '/data/',
];

for (const route of routes) {
  test(`no serious accessibility findings on ${route}`, async ({ page }) => {
    const response = await page.goto(route);
    expect(response?.status(), `${route} should exist`).toBeLessThan(400);
    const results = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
      .analyze();
    const serious = results.violations.filter((v) =>
      ['serious', 'critical'].includes(v.impact ?? ''),
    );
    expect(
      serious.map((v) => `${v.id}: ${v.help} (${v.nodes.length} nodes) ${v.nodes[0]?.html.slice(0, 160) ?? ''}`),
    ).toEqual([]);
  });
}

test('the home page carries the retrospective framing', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('body')).toContainText(/retrospective/i);
  await expect(page.locator('body')).toContainText(/screening indication/i);
});

test('a site marked insufficient data shows no figure and is never ranked, even with a median', async ({ page }) => {
  // In the fixture, Acme Fill carries a median but its 90% range is too wide for an estimate.
  await page.goto('/sites/');
  const ranked = page.locator('section[aria-labelledby="ranked"]');
  await expect(ranked).toContainText('Newby Island');
  await expect(ranked).not.toContainText('Acme');
  const row = page.locator('.sites-table tbody tr', { hasText: 'Acme Fill' });
  await expect(row).toContainText('Not enough data yet');
  await expect(row).toContainText('too wide');
  await expect(row).not.toContainText('t/yr');
  // Sorting by the estimate, either way, keeps every landfill without one after the ranked ones.
  const names = () => page.locator('.sites-table tbody tr th a').allTextContents();
  const sort = page.locator('.sites-table th button', { hasText: 'Estimate' });
  expect((await names()).slice(0, 2)).toEqual(['Newby Island Landfill', 'Potrero Hills Landfill']);
  await sort.click();
  await expect(page.locator('.sites-table th[aria-sort="ascending"]')).toContainText('Estimate');
  expect((await names()).slice(0, 4)).toEqual(['Altamont Landfill', 'Potrero Hills Landfill', 'Newby Island Landfill', 'Acme Fill']);
  await page.goto('/');
  const card = page.locator('.site-card', { hasText: 'Acme Fill' });
  await expect(card).toContainText('Not enough data yet');
  await expect(card).not.toContainText(/t\/yr|tonnes/);
});

test('the landfills table filters by region and by how closely a landfill is followed', async ({ page }) => {
  // The review fixture holds five landfills studied in depth and four screened, in two regions.
  await page.goto('/sites/');
  await expect(page.locator('main .lede')).toHaveText('Nine landfills in the Bay Area and the North Valley: five studied in depth, the rest screened with the same public data.');
  const rows = page.locator('.sites-table tbody tr');
  const count = page.locator('.sites-count');
  await expect(rows).toHaveCount(9);
  await expect(count).toHaveText('9 of 9 landfills shown, 3 with an estimate.');
  await page.locator('.sites-filters label', { hasText: 'Region' }).locator('select').selectOption({ label: 'North Valley' });
  await expect(rows).toHaveCount(2);
  await expect(count).toHaveText('2 of 9 landfills shown, 0 with an estimate.');
  await expect(rows.first()).toContainText('No estimate yet');
  await page.locator('.sites-filters label', { hasText: 'Region' }).locator('select').selectOption({ label: 'All regions' });
  await page.locator('.sites-filters label', { hasText: 'Show' }).locator('select').selectOption({ label: 'Studied in depth' });
  await expect(rows).toHaveCount(5);
  await page.locator('.sites-table th button', { hasText: 'Plume days' }).click();
  await expect(page.locator('.sites-table th[aria-sort="descending"]')).toContainText('Plume days');
  await expect(rows.first()).toContainText('Newby Island');
  // A phone gets the same landfills as a list, with no sideways scroll of the page.
  await page.setViewportSize({ width: 375, height: 812 });
  await expect(page.locator('.sites-table')).toBeHidden();
  await expect(page.locator('.sites-cards li')).toHaveCount(5);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test('the home page counts its landfills from the data and shows cards for those studied in depth', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('.hero .lede')).toHaveText('What satellites have seen of methane from nine landfills in the Bay Area and the North Valley.');
  await expect(page.locator('#landfills')).toHaveText('The five landfills studied in depth');
  await expect(page.locator('.site-card')).toHaveCount(5);
  await expect(page.locator('.site-card', { hasText: 'Kiefer' })).toHaveCount(0);
  await expect(page.locator('[data-testid="screened-note"]')).toContainText('Four more are screened with the same data.');
});

test('a screened landfill says it has no estimate yet, and why', async ({ page }) => {
  await page.goto('/sites/kiefer/');
  await expect(page.locator('main .lede')).toContainText('This landfill is screened');
  const estimate = page.locator('section[aria-labelledby="estimate"]');
  await expect(estimate).toContainText('No estimate yet');
  await expect(estimate).toContainText('not yet part of a model fit');
  await expect(estimate).not.toContainText('Insufficient data');
  await expect(page.locator('.headline-figure')).toHaveCount(0);
});

test('a figure from the screening fit says so wherever it is shown', async ({ page }) => {
  // In the fixture a screening fit supplies Altamont's figure and marks Keller Canyon as
  // insufficient data; the landfills studied in depth keep the main fit's figures.
  await page.goto('/sites/altamont/');
  const note = page.locator('[data-testid="screening-fit"]');
  await expect(note).toContainText('This figure comes from the screening fit, one model fitted to all 7 landfills together.');
  await expect(note).toContainText('provisional');
  await expect(page.locator('.figure-range')).toContainText('provisional');
  await page.goto('/sites/newby-island/');
  await expect(page.locator('.headline-figure')).toHaveCount(1);
  await expect(page.locator('[data-testid="screening-fit"]')).toHaveCount(0);
  await page.goto('/sites/keller-canyon/');
  await expect(page.locator('section[aria-labelledby="estimate"]')).toContainText('Insufficient data');
  await expect(page.locator('.headline-figure')).toHaveCount(0);

  await page.goto('/sites/');
  await expect(page.locator('.sites-table tbody tr', { hasText: 'Altamont' })).toContainText('screening fit');
  await expect(page.locator('.sites-table tbody tr', { hasText: 'Newby Island' })).not.toContainText('screening fit');
  await expect(page.locator('[data-testid="chart-fits"]')).toContainText('Figures for screened landfills come from the screening fit');
  await page.locator('summary', { hasText: 'What the estimates mean' }).click();
  await expect(page.locator('[data-testid="screening-fit-note"]')).toContainText('one model fitted to all seven landfills together');
  await page.goto('/methods/');
  await expect(page.locator('[data-testid="two-fits"]')).toContainText('Two model fits sit side by side.');
  await expect(page.locator('[data-testid="two-fits"]')).toContainText('with a term that lets the regions differ');
});

test('a record names the air district its landfill falls under', async ({ page }) => {
  // The fixture has records at landfills in two air districts.
  await page.goto('/checks/');
  const table = page.locator('.checks-table');
  await expect(table.locator('tbody tr', { hasText: 'Sonoma Central' })).toContainText('Bay Area AQMD notice');
  await expect(table.locator('tbody tr', { hasText: 'Kiefer' })).toContainText('Sacramento Metro AQMD inspection');
  await expect(table).not.toContainText('Air District');
  await page.goto('/sites/kiefer/');
  await expect(page.locator('section[aria-labelledby="checks"]')).toContainText('Sacramento Metro AQMD inspection');
  await expect(page.locator('[data-testid="air-district"]')).toHaveText("Sacramento Metro AQMD (from CARB's 2004 district outlines; not yet checked with the district)");
});

test('the site stays light when the system asks for dark', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.goto('/');
  const background = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  expect(background).toBe('rgb(255, 255, 255)');
});

test('the home page has one main next step and no moving carousels', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('main .button.primary')).toHaveCount(1);
  await expect(page.locator('.steps > li')).toHaveCount(3);
  await expect(page.locator('.carousel')).toHaveCount(0);
});

test('the home page has one dark stretch and no font from another host', async ({ page }) => {
  const hosts = new Set<string>();
  page.on('request', (r) => { if (/\.(woff2?|ttf|otf)(\?|$)/.test(r.url())) hosts.add(new URL(r.url()).host); });
  await page.goto('/');
  await expect(page.locator('main .set-dark')).toHaveCount(1);
  for (const set of ['.set-white', '.set-blue', '.set-green']) await expect(page.locator(`main ${set}`).first()).toBeVisible();
  // Every count card links to the page behind its figure.
  const cards = page.locator('.stats .stat');
  expect(await cards.count()).toBeGreaterThan(0);
  for (const href of await cards.evaluateAll((els) => els.map((e) => e.getAttribute('href')))) expect(href).toMatch(/^\//);
  // No decorative step numbers.
  await expect(page.locator('.step-number')).toHaveCount(0);
  expect(await page.evaluate(() => getComputedStyle(document.body).fontFamily)).toContain('Inter');
  expect([...hosts].every((h) => h === '127.0.0.1:4321')).toBe(true);
});

// The blocks the reveal moves: the same list as TARGETS in src/layouts/Base.astro.
const REVEALED = 'main.wrap > :not(astro-island), .band > .wrap > :not(.stats, .points, .site-cards, .steps), .stats > li, .points > li, .site-cards > li, .steps > li';
const hiddenBlocks = (selector: string) =>
  [...document.querySelectorAll(selector)].filter((el) => el.getClientRects().length > 0 && getComputedStyle(el).opacity !== '1').length;

for (const route of ['/', '/sites/', '/sites/newby-island/', '/checks/', '/methods/']) {
  test(`blocks on ${route} fade in as they come into view, and none stays hidden`, async ({ page }) => {
    // The runs use reduced motion; this test asks for full motion.
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    await page.goto(route);
    await expect(page.locator('html')).toHaveClass(/reveal-on/);
    // The opening screen arrives by itself.
    await expect(page.locator('main h1')).toHaveCSS('opacity', '1');
    // Scrolling to the foot of the page brings in everything else.
    for (let i = 0; i < 80; i += 1) {
      const atFoot = await page.evaluate(() => {
        window.scrollBy(0, window.innerHeight * 0.8);
        return window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2;
      });
      if (atFoot) break;
      await page.waitForTimeout(50);
    }
    await expect.poll(() => page.evaluate(hiddenBlocks, REVEALED), { timeout: 5_000 }).toBe(0);
  });
}

test('with reduced motion nothing is hidden and nothing moves', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('html')).not.toHaveClass(/reveal-on/);
  expect(await page.evaluate(hiddenBlocks, REVEALED)).toBe(0);
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
});

test('the map page has no motion of its own', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/map/');
  await expect(page.locator('html')).not.toHaveAttribute('data-motion', /.*/);
  await expect(page.locator('html')).not.toHaveClass(/reveal-on/);
  expect(await page.evaluate(hiddenBlocks, REVEALED)).toBe(0);
  // Pointing at a link changes its colour at once, with no transition.
  expect(await page.locator('.site-nav a').first().evaluate((el) => getComputedStyle(el).transitionDuration)).toBe('0s');
  await page.locator('#about-map > summary').click();
  expect(await page.evaluate(() => document.getAnimations().filter((a) => (a as CSSAnimation).animationName === 'slide-down').length)).toBe(0);
});

test('the map steps through plumes month by month', async ({ page }) => {
  await page.goto('/map/');
  const load = page.getByRole('button', { name: 'Load the map now' });
  // The map may start loading on its own as it scrolls into view, so the button can vanish.
  if (await load.isVisible()) await load.click({ timeout: 3000 }).catch(() => undefined);
  const label = page.locator('.timeline-label');
  await expect(label).toContainText(/All dates, \w{3} \d{4} to \w{3} \d{4} · \d+ plumes? seen, \d+ traced to the landfills/);
  // One region at a time: its landfills only, and the plumes that go with them. The counts
  // come from the data, so this holds whether or not the basemap has loaded.
  const everywhere = await label.textContent();
  await page.getByLabel('North Valley', { exact: true }).check();
  await expect(label).toContainText(/All dates, \w{3} \d{4} to \w{3} \d{4} · \d+ plumes? seen, \d+ traced to the landfills/);
  await expect(label).not.toHaveText(everywhere ?? '');
  await page.getByLabel('All regions', { exact: true }).check();
  await expect(label).toHaveText(everywhere ?? '');
  await page.getByLabel('By month').check();
  const slider = page.locator('.timeline-slider');
  await expect(slider).toBeVisible();
  await expect(label).toContainText(/^[A-Z][a-z]+ \d{4} · \d+ plumes? seen, \d+ traced to the landfills/);
  const first = await label.textContent();
  await slider.fill(await slider.getAttribute('max') ?? '1');
  await expect(label).not.toHaveText(first ?? '');
  await page.getByLabel('By quarter').check();
  await expect(label).toContainText(/^[A-Z][a-z]{2} to [A-Z][a-z]{2} \d{4} · \d+ plumes? seen, \d+ traced to the landfills/);
  const play = page.locator('.timeline .play');
  await play.click();
  await expect(play).toHaveAttribute('aria-pressed', 'true');
  await play.click();
  await expect(play).toHaveAttribute('aria-pressed', 'false');
  // The filters and the full key stay one click away, closed at first.
  await expect(page.locator('details.map-more')).not.toHaveAttribute('open', '');
  // The loaded map and its timeline pass the same accessibility scan as the pages.
  await page.locator('details.map-more summary').click();
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  const serious = results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? ''));
  expect(serious.map((v) => `${v.id}: ${v.help} ${v.nodes[0]?.html.slice(0, 160) ?? ''}`)).toEqual([]);
});

test('the fine-particle layer is off at first and, when on, is keyed as context with its source', async ({ page }) => {
  const pictures: string[] = [];
  page.on('request', (r) => {
    if (r.url().includes('/context/pm25.png')) pictures.push(r.url());
  });
  await page.goto('/map/');
  const load = page.getByRole('button', { name: 'Load the map now' });
  if (await load.isVisible()) await load.click({ timeout: 3000 }).catch(() => undefined);
  await expect(page.locator('.timeline-label')).toContainText(/plumes? seen/);
  const legend = page.locator('[data-testid="air-legend"]');
  const toggle = page.getByLabel(/Fine particles in the air, \d{4} average \(context\)/);
  // Off on load: no key, and the picture is not fetched with the page.
  await expect(legend).toHaveCount(0);
  await page.locator('details.map-more summary').click();
  await expect(toggle).not.toBeChecked();
  expect(pictures).toEqual([]);
  // On: the key gives the title, unit, scale, the fixed sentences, the source and the licence.
  await toggle.check();
  await expect(legend).toBeVisible();
  await expect(legend).toHaveAttribute('data-measure-kind', 'context');
  await expect(legend.getByRole('heading')).toHaveText(/^Fine particles \(PM2\.5\), \d{4} average$/);
  await expect(legend).toContainText('µg/m³ (micrograms per cubic metre)');
  await expect(legend).toContainText('Fine particles come from many sources, such as traffic, wood burning, industry and wildfire smoke.');
  await expect(legend).toContainText('It is not a measure of what any landfill emits and is not attributed to the landfills on this map.');
  await expect(legend.getByRole('link', { name: /Washington University in St\. Louis, SatPM V6\.GL\.03/ })).toHaveAttribute('href', 'https://www.satpm.org/v6-gl-03');
  await expect(legend.getByRole('link', { name: 'CC BY 4.0' })).toHaveAttribute('href', 'https://creativecommons.org/licenses/by/4.0/');
  // The licence asks for any change to be named.
  await expect(legend).toContainText('Clipped to the region, resampled and coloured for this map.');
  // Nothing in the key names a landfill or judges the air.
  await expect(legend).not.toContainText(/\b(good|unhealthy|safe|dangerous|moderate|hazardous|AQI|standard)\b/i);
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => `${v.id}: ${v.nodes[0]?.html.slice(0, 160) ?? ''}`)).toEqual([]);
  // Off again: the key goes with it.
  await toggle.uncheck();
  await expect(legend).toHaveCount(0);
  // The page's own text carries the same fixed sentences, where the wording check reads them.
  await expect(page.locator('#about-air-layer')).toContainText('not attributed to the landfills on this map');
});

test('the county and air district lines are keyed with their sources and the district date', async ({ page }) => {
  await page.goto('/map/');
  const load = page.getByRole('button', { name: 'Load the map now' });
  if (await load.isVisible()) await load.click({ timeout: 3000 }).catch(() => undefined);
  await expect(page.locator('.timeline-label')).toContainText(/plumes? seen/);
  await page.locator('details.map-more summary').click();
  // The fixture carries one made-up line of each kind.
  await expect(page.getByLabel('County and air district lines', { exact: true })).toBeChecked();
  const key = page.getByRole('list', { name: 'Full key' });
  await expect(key).toContainText('County and air district');
  const note = page.locator('[data-testid="lines-note"]');
  await expect(note).toContainText('Lines are for reference only.');
  await expect(note).toContainText('US Census Bureau, 2025 Cartographic Boundary Files');
  await expect(note).toContainText('California Air Resources Board, air district boundaries as of March 2004');
  await expect(note).toContainText('Air district lines are as of March 2004: check them against the current district.');
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => `${v.id}: ${v.nodes[0]?.html.slice(0, 160) ?? ''}`)).toEqual([]);
});

test('with county lines only, the map names no air district', async ({ page }) => {
  // What the public map gets while CARB's terms are unconfirmed: county lines alone.
  await page.route('**/data/boundaries.geojson', async (route) => {
    const fc = await (await route.fetch()).json();
    fc.features = fc.features.filter((f: { properties: { kind: string } }) => f.properties.kind === 'county');
    await route.fulfill({ json: fc });
  });
  await page.goto('/map/');
  const load = page.getByRole('button', { name: 'Load the map now' });
  if (await load.isVisible()) await load.click({ timeout: 3000 }).catch(() => undefined);
  await expect(page.locator('.timeline-label')).toContainText(/plumes? seen/);
  await page.locator('details.map-more summary').click();
  await expect(page.getByLabel('County lines', { exact: true })).toBeChecked();
  await expect(page.getByLabel('County and air district lines', { exact: true })).toHaveCount(0);
  const note = page.locator('[data-testid="lines-note"]');
  await expect(note).toContainText('US Census Bureau, 2025 Cartographic Boundary Files');
  await expect(note).not.toContainText(/air district/i);
  await expect(page.getByRole('list', { name: 'Full key' })).not.toContainText(/air district/i);
});

test('the map and site pages lead with one sentence and keep the notices', async ({ page }) => {
  for (const route of ['/map/', '/sites/newby-island/']) {
    await page.goto(route);
    await expect(page.locator('main .lede')).toHaveCount(1);
    await expect(page.locator('.banner', { hasText: 'Provisional' })).toHaveCount(1);
    await expect(page.locator('body')).toContainText(/screening indication/i);
    await expect(page.locator('main details.more').first()).toBeAttached();
  }
  await page.goto('/sites/newby-island/');
  await expect(page.locator('.headline-figure')).toContainText('tonnes a year');
  await expect(page.locator('[data-testid="model-instruments"]')).toBeHidden();
});

test('counts of CO2 plumes say when a landfill or a year was not searched', async ({ page }) => {
  // In the fixture, Newby Island was searched in 2024 (no plume) and 2025 (one plume); Potrero
  // Hills has a plume in a year with no listed pass; Shoreline was not searched.
  await page.goto('/sites/newby-island/');
  await page.locator('#observed summary').click();
  const section = page.locator('#observed [data-source="carbonmapper-co2"]');
  const rows = section.locator('tbody tr');
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toHaveText(/2025\s*4\s*1/);
  await expect(rows.nth(1)).toHaveText(/2024\s*6\s*0/);
  await expect(section.locator('caption')).toContainText('was not searched');
  await expect(section.locator('caption')).toContainText('CO2 is not estimated here');
  await expect(section).toContainText('does not mean no CO2');
  // the CO2 source shares Carbon Mapper's credit line, which the footer names once
  expect(((await page.locator('footer').textContent()) ?? '').match(/Carbon Mapper, non-commercial use/g)).toHaveLength(1);
  const results = await new AxeBuilder({ page }).include('#observed').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/potrero-hills/');
  await page.locator('#observed summary').click();
  await expect(page.locator('#observed [data-source="carbonmapper-co2"] tbody tr')).toHaveText(/2025\s*not listed\s*1/);

  await page.goto('/sites/shoreline/');
  const empty = page.locator('#observed');
  await empty.locator('summary').click();
  await expect(empty.locator('table')).toHaveCount(0);
  await expect(empty.locator('[data-source="carbonmapper-co2"]')).toContainText('Not searched');
});

test('older aircraft passes are counted apart from the estimate and from the CO2 search', async ({ page }) => {
  // In the fixture, Newby Island was flown over in 2017 (plumes on two days) and 2020 (none),
  // with a plume day in 2018 and no counted pass; Shoreline was not flown over.
  await page.goto('/sites/newby-island/');
  await expect(page.locator('#observed summary')).toHaveText('Plumes searched for near this landfill');
  await page.locator('#observed summary').click();
  const section = page.locator('#observed [data-source="carbonmapper-history"]');
  await expect(section.locator('h3')).toHaveText('Carbon Mapper aircraft passes, 2016 to July 2022');
  const rows = section.locator('tbody tr');
  await expect(rows).toHaveCount(3);
  await expect(rows.nth(0)).toHaveText(/2020\s*2\s*0/);
  await expect(rows.nth(1)).toHaveText(/2018\s*not listed\s*1/);
  await expect(rows.nth(2)).toHaveText(/2017\s*3\s*2/);
  const caption = section.locator('caption');
  await expect(caption).toContainText('a few days in a few years');
  await expect(caption).toContainText('not part of the methane estimate');
  await expect(section).toContainText('AVIRIS-NG');
  // each source's own sentence stays under its own table
  await expect(caption).not.toContainText('CO2');
  await expect(page.locator('#observed [data-source="carbonmapper-co2"] caption')).not.toContainText('aircraft');
  const results = await new AxeBuilder({ page }).include('#observed').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  // Its own estimate sits below the counts, never in their table, and says what it is
  await expect(section.locator('thead')).not.toContainText('Annual methane');
  const earlier = section.getByTestId('earlier-estimate');
  await expect(earlier.locator('h4')).toHaveText('Estimate for the earlier period, 2017 to 2022');
  await expect(earlier).toContainText('different period');
  await expect(earlier).toContainText('not comparable digit for digit');
  await expect(earlier.locator('dd').first()).toHaveText('6,100 t/yr (90% range 3,200 to 11,000 t/yr)');
  await expect(earlier.locator('dd').nth(1)).toHaveText('72% (90% range 45 to 91%)');

  await page.goto('/sites/potrero-hills/');
  await page.locator('#observed summary').click();
  const few = page.locator('#observed').getByTestId('earlier-estimate');
  await expect(few.locator('dd').first()).toHaveText('insufficient data: too few usable passes (1; at least 8 needed)');
  await expect(few.locator('dt')).toHaveCount(3);

  await page.goto('/sites/shoreline/');
  await page.locator('#observed summary').click();
  const empty = page.locator('#observed [data-source="carbonmapper-history"]');
  await expect(empty.getByTestId('earlier-estimate')).toHaveCount(0);
  await expect(empty.locator('table')).toHaveCount(0);
  await expect(empty).toContainText('Not searched');
});

test('a list of detections only never says a year or a landfill was not searched', async ({ page }) => {
  // In the fixture, UNEP lists plumes at Potrero Hills on three days in 2023 and one in 2026, and
  // at no other landfill.
  await page.goto('/sites/potrero-hills/');
  await page.locator('#observed summary').click();
  const section = page.locator('#observed [data-source="unep-plumes"]');
  await expect(section.locator('h3')).toHaveText('UNEP Eye on Methane, plumes listed in satellite scenes');
  const rows = section.locator('tbody tr');
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toHaveText(/2026\s*1\s*1\s*not listed\s*0/);
  await expect(rows.nth(1)).toHaveText(/2023\s*3\s*2\s*1\s*1/);
  const caption = section.locator('caption');
  await expect(caption).toContainText('does not say which days were searched');
  await expect(caption).not.toContainText('was not searched');
  // the other counted sources keep their own sentence
  await expect(page.locator('#observed [data-source="carbonmapper-co2"] caption')).toContainText('was not searched');
  const results = await new AxeBuilder({ page }).include('#observed').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/shoreline/');
  await page.locator('#observed summary').click();
  const empty = page.locator('#observed [data-source="unep-plumes"]');
  await expect(empty.locator('table')).toHaveCount(0);
  await expect(empty).toContainText('None listed');
  await expect(empty).not.toContainText('Not searched');
});

test('reported figures show a gap as "not reported", never as zero', async ({ page }) => {
  // In the fixture, Potrero Hills has a landfill figure for 2023 and one combustion figure for
  // 2018, so each year has one measure with no figure; Shoreline has nothing on file.
  await page.goto('/sites/potrero-hills/');
  await page.locator('#reported summary').click();
  const section = page.locator('#reported [data-source="ghgrp"]');
  const rows = section.locator('tbody tr');
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toHaveText(/2023\s*30,862\s*not reported/);
  await expect(rows.nth(1)).toHaveText(/2018\s*not reported\s*412/);
  await expect(section.locator('caption')).toContainText('It does not mean zero');
  await expect(section).toContainText('Not reported for this landfill in any year: Biogenic CO2');
  const results = await new AxeBuilder({ page }).include('#reported').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/shoreline/');
  await page.locator('#reported summary').click();
  const empty = page.locator('#reported [data-source="ghgrp"]');
  await expect(empty.locator('table')).toHaveCount(0);
  await expect(empty).toContainText('No figures from this source are on file for this landfill');
});

test("the detail behind a landfill's reported methane gets its own yearly table, in EPA's units", async ({ page }) => {
  // In the fixture, Newby Island has two years, with no HH-6 result filed for 2022; Sonoma
  // Central has only the total and the model's figure; Shoreline has nothing on file.
  const detail = '#reported [data-source="ghgrp-detail"]';
  const head = page.locator(`${detail} thead th`);
  await page.goto('/sites/newby-island/');
  await page.locator('#reported summary').click();
  // Its own table, after the one with the GHGRP totals in t CO2e
  const sources = await page.locator('#reported [data-testid="reported-measures"]').evaluateAll((els) => els.map((e) => e.getAttribute('data-source')));
  expect(sources.indexOf('ghgrp-detail')).toBe(sources.indexOf('ghgrp') + 1);
  await expect(page.locator(`${detail} h3`)).toHaveText('US EPA Greenhouse Gas Reporting Program, landfill methane detail (subpart HH)');
  await expect(head).toHaveCount(7);
  await expect(head.nth(1)).toHaveText('Reported total methane (t CH4)');
  await expect(head.nth(4)).toHaveText('Share counted as caught (fraction)');
  const rows = page.locator(`${detail} tbody tr`);
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toHaveText(/2023\s*2,222\s*8,000\s*6,000\s*0\.714\s*201\s*2,222/);
  await expect(rows.nth(1).locator('td').nth(4)).toHaveText('not reported'); // a blank, never a zero
  await expect(page.locator(detail)).toContainText("The operator's own total, calculated with EPA's method, not measured.");
  await expect(page.locator(detail)).toContainText('It is not measured by EPA or by this project.');
  await expect(page.locator(`${detail} caption`)).toContainText('It does not mean zero');
  const results = await new AxeBuilder({ page }).include('#reported').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);
  // A phone scrolls the table inside its own region, never the page.
  await page.setViewportSize({ width: 375, height: 812 });
  await page.locator(detail).scrollIntoViewIfNeeded();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

  await page.goto('/sites/sonoma-central/');
  await page.locator('#reported summary').click();
  await expect(head).toHaveCount(3);
  await expect(page.locator(detail)).toContainText('Not reported for this landfill in any year: Methane caught by the gas system');

  await page.goto('/sites/shoreline/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${detail} table`)).toHaveCount(0);
  await expect(page.locator(detail)).toContainText('No figures from this source are on file for this landfill');
});

test("EPA's landfill gas file is shown as a list of facts, and a blank as \"not listed\"", async ({ page }) => {
  // In the fixture, Newby Island has every figure; Sonoma Central has a waste figure with no
  // year, no gas figures and no running project; Kiefer comes through an unchecked match;
  // Shoreline is not matched to the file.
  const lmop = '#reported [data-source="epa-lmop"]';
  const row = (name: string) => page.locator(`${lmop} tbody tr`).filter({ has: page.getByRole('rowheader', { name, exact: true }) });
  await page.goto('/sites/newby-island/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${lmop} tbody tr`)).toHaveCount(7);
  await expect(page.locator(`${lmop} caption`)).toContainText('file of Sep 2024');
  await expect(page.locator(`${lmop} caption`)).toContainText('It does not mean zero');
  await expect(row('Waste in place')).toContainText('30,000,000 short tons');
  await expect(row('Year of the waste-in-place figure')).toHaveText(/2022$/); // a year, so no comma
  await expect(row('Landfill gas flared')).toContainText('1.234 million standard cubic feet a day');
  await expect(row('Energy projects running')).toHaveText(/2$/);
  await expect(row('Types of energy project running')).toContainText('Reciprocating Engine');
  await expect(page.locator(`${lmop} [data-testid="match-unchecked"]`)).toHaveCount(0);
  const results = await new AxeBuilder({ page }).include('#reported').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/sonoma-central/');
  await page.locator('#reported summary').click();
  await expect(row('Year of the waste-in-place figure')).toContainText('not listed');
  await expect(row('Landfill gas collected')).toContainText('not listed');
  await expect(row('Energy projects running')).toHaveText(/0$/); // a true zero: listed, none running

  await page.goto('/sites/kiefer/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${lmop} [data-testid="match-unchecked"]`)).toContainText('not yet been checked by hand');

  await page.goto('/sites/shoreline/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${lmop} table`)).toHaveCount(0);
  await expect(page.locator(lmop)).toContainText('No figures from this source are on file for this landfill');
});

test("counts from an operator's reports to EPA are shown per reporting period, as the operator's own statement", async ({ page }) => {
  // In the fixture, Newby Island has two reports, each with one kind the operator listed
  // nothing for; Sonoma Central's report gives a period that ends before it starts; Kiefer
  // comes through an unchecked match; Shoreline has no report on file.
  const filed = '#reported [data-source="epa-webfire"]';
  const row = (name: string) => page.locator(`${filed} tbody tr`).filter({ has: page.getByRole('rowheader', { name, exact: true }) });
  await page.goto('/sites/newby-island/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${filed} thead th`).first()).toHaveText('Reporting period');
  await expect(page.locator(`${filed} thead th`)).toHaveCount(5);
  await expect(page.locator(`${filed} tbody tr`)).toHaveCount(2);
  await expect(page.locator(`${filed} tbody th`).first()).toHaveText('Aug 1, 2025 to Jan 31, 2026'); // newest first
  await expect(row('Feb 1, 2025 to Jul 31, 2025').locator('td').first()).toHaveText('1,234');
  await expect(row('Feb 1, 2025 to Jul 31, 2025').locator('td').last()).toHaveText('none listed'); // never a zero
  await expect(row('Aug 1, 2025 to Jan 31, 2026').locator('td').nth(2)).toHaveText('none listed');
  await expect(page.locator(filed)).toContainText("the operator's own records");
  await expect(page.locator(filed)).toContainText('not findings by EPA or by this project');
  await expect(page.locator(`${filed} caption`)).toContainText('do not show how one landfill compares with another');
  await expect(page.locator(filed)).toContainText('not by itself a breach of the limit');
  await expect(page.locator(`${filed} a`)).toHaveCount(2); // each report as EPA posts it
  await expect(page.locator(`${filed} a`).first()).toHaveAttribute('href', /dspERTDocumentDetails\.cfm\?ID=900002$/);
  await expect(page.locator(`${filed} [data-testid="match-unchecked"]`)).toHaveCount(0);
  await expect(page.locator(`${filed} [data-testid="period-as-written"]`)).toHaveCount(0);
  const results = await new AxeBuilder({ page }).include('#reported').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/sonoma-central/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${filed} tbody th`)).toHaveText('Jun 1, 2026 to Nov 30, 2025'); // kept as written
  await expect(page.locator(`${filed} [data-testid="period-as-written"]`)).toContainText('as the operator wrote it');

  await page.goto('/sites/kiefer/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${filed} [data-testid="match-unchecked"]`)).toContainText('not yet been checked by hand');

  await page.goto('/sites/shoreline/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${filed} table`)).toHaveCount(0);
  await expect(page.locator(filed)).toContainText('No figures from this source are on file for this landfill');
});

test("yearly counts of the air district's notices are shown as the agency's own records, with a true 0", async ({ page }) => {
  // In the fixture, Newby Island has four covered years, one with none; Shoreline comes through
  // an unchecked match; Sonoma Central is not matched. The counts are restricted (the source's
  // terms are not settled), so only a review build shows them.
  const notices = '#reported [data-source="baaqmd-notices"]';
  const row = (year: string) => page.locator(`${notices} tbody tr`).filter({ has: page.getByRole('rowheader', { name: year, exact: true }) });
  await page.goto('/sites/newby-island/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${notices} h3`)).toHaveText('Bay Area Air District, table of notices it has issued');
  await expect(page.locator(`${notices} thead th`)).toHaveText(['Year', 'Notices the air district issued', 'Of these, notices citing the landfill gas rule']);
  await expect(page.locator(`${notices} tbody th`)).toHaveText(['2025', '2024', '2023', '2022']); // newest first
  await expect(row('2024').locator('td')).toHaveText(['7', '3']);
  await expect(row('2023').locator('td')).toHaveText(['0', '0']); // the table covers the year: a true zero
  await expect(page.locator(`${notices} caption`)).toContainText('a 0 means the list holds none for that year');
  await expect(page.locator(`${notices} caption`)).toContainText('do not show how one landfill compares with another');
  await expect(page.locator(notices)).toContainText("the air district's statement that it believes one of its rules was broken");
  await expect(page.locator(notices)).toContainText('not findings by this project');
  await expect(page.locator(`${notices} a`)).toHaveAttribute('href', /baaqmd\.gov\//);
  await expect(page.locator(`${notices} [data-testid="match-unchecked"]`)).toHaveCount(0);
  const results = await new AxeBuilder({ page }).include('#reported').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/shoreline/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${notices} tbody tr`)).toHaveCount(2);
  await expect(page.locator(`${notices} [data-testid="match-unchecked"]`)).toContainText('not yet been checked by hand');

  await page.goto('/sites/sonoma-central/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${notices} table`)).toHaveCount(0);
  await expect(page.locator(notices)).toContainText('No figures from this source are on file for this landfill');
});

test("a landfill's reported air pollutants are one inventory year, listed as measure and figure", async ({ page }) => {
  // In the fixture (review copy; CARB's terms are not settled), Newby Island's record lists every
  // criteria pollutant and seven of the eight substances, one of them very small; Shoreline's
  // record is matched by name only and lists no toxic substance; Sonoma Central has no record.
  const criteria = '#reported [data-source="carb-criteria"]';
  const toxics = '#reported [data-source="carb-toxics"]';
  const row = (group: string, name: string) => page.locator(`${group} tbody tr`).filter({ has: page.getByRole('rowheader', { name, exact: true }) });
  await page.goto('/sites/newby-island/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${criteria} h3`)).toHaveText('California Air Resources Board emission inventory: common air pollutants');
  await expect(page.locator(`${criteria} thead th`)).toHaveText(['Measure', 'As listed']); // a list, not a row a year
  await expect(page.locator(`${criteria} tbody tr`)).toHaveCount(8);
  await expect(page.locator(`${criteria} caption`)).toContainText('As listed for the 2024 inventory');
  await expect(page.locator(`${criteria} caption`)).toContainText('It does not mean zero');
  await expect(page.locator(criteria)).toContainText('They are not measurements by CARB or by this project.');
  await expect(row(criteria, 'Facility record')).toContainText('MADE-UP DISPOSAL CO');
  await expect(row(criteria, 'Total organic gases (TOG)')).toContainText('4,322 short tons/yr');
  await expect(page.locator(criteria)).toContainText('Methane is included.');
  await expect(page.locator(`${toxics} tbody tr`)).toHaveCount(8);
  await expect(row(toxics, 'Hydrogen sulfide')).toContainText('12,346 lb/yr');
  await expect(row(toxics, 'Vinyl chloride (chloroethene)')).toContainText('0.000046 lb/yr'); // never rounded to 0
  await expect(row(toxics, 'Hexane').locator('td')).toHaveText('not listed'); // never a zero
  await expect(page.locator(toxics)).toContainText('may date from an earlier inventory year');
  await expect(page.locator(`${criteria} [data-testid="match-unchecked"]`)).toHaveCount(0);
  await expect(page.locator(`${criteria} a`)).toHaveAttribute('href', /arb\.ca\.gov\/app\/emsinv\/iframe\/facinfo\/facdet\.php/);
  const results = await new AxeBuilder({ page }).include('#reported').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);
  // On a phone the names wrap, so each figure stays in view without scrolling the table.
  await page.setViewportSize({ width: 375, height: 812 });
  for (const group of [criteria, toxics]) {
    const fits = await page.locator(`${group} table`).evaluate((t) => t.getBoundingClientRect().width <= (t.parentElement?.getBoundingClientRect().width ?? 0) + 1);
    expect(fits).toBe(true);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

  await page.goto('/sites/shoreline/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${criteria} [data-testid="match-unchecked"]`)).toContainText('not yet been checked by hand');
  await expect(row(criteria, 'Carbon monoxide (CO)')).toContainText('0 short tons/yr'); // a listed 0 stays 0
  await expect(row(criteria, 'Reactive organic gases (ROG)').locator('td')).toHaveText('not listed');
  await expect(page.locator(`${toxics} table`)).toHaveCount(0);
  await expect(page.locator(toxics)).toContainText('No figures from this source are on file for this landfill');
});

test("a landfill's figures in EPA's emissions inventory are one year, listed, and open", async ({ page }) => {
  // In the fixture, Newby Island's confirmed record lists every criteria pollutant and five of
  // the seven substances, one very small and one a listed 0; perc and ethylene dichloride read
  // "not listed". No other landfill has a confirmed record.
  const criteria = '#reported [data-source="epa-nei-criteria"]';
  const toxics = '#reported [data-source="epa-nei-toxics"]';
  const row = (group: string, name: string) => page.locator(`${group} tbody tr`).filter({ has: page.getByRole('rowheader', { name, exact: true }) });
  await page.goto('/sites/newby-island/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${criteria} h3`)).toHaveText('US EPA National Emissions Inventory: common air pollutants');
  await expect(page.locator(`${criteria} thead th`)).toHaveText(['Measure', 'As listed']);
  await expect(page.locator(`${criteria} tbody tr`)).toHaveCount(7);
  await expect(page.locator(`${criteria} caption`)).toContainText('As listed for the 2023 inventory');
  await expect(page.locator(criteria)).toContainText('they are not measurements by EPA or by this project');
  await expect(row(criteria, 'Facility record')).toContainText('EIS facility 9000011');
  await expect(row(criteria, 'Sulfur dioxide (SO2)')).toContainText('0 short tons/yr'); // a listed 0 stays 0
  await expect(page.locator(criteria)).toContainText("so this is not the landfill's methane");
  await expect(page.locator(`${toxics} tbody tr`)).toHaveCount(7);
  await expect(row(toxics, 'Vinyl chloride (chloroethene)')).toContainText('0.000046 lb/yr');
  await expect(row(toxics, 'Perc (tetrachloroethylene)').locator('td')).toHaveText('not listed');
  await expect(page.locator(`${criteria} [data-testid="match-unchecked"]`)).toHaveCount(0);
  await expect(page.locator(`${criteria} a`)).toHaveAttribute('href', /epa\.gov\/air-emissions-inventories/);
  const results = await new AxeBuilder({ page }).include('#reported').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/sonoma-central/');
  await page.locator('#reported summary').click();
  await expect(page.locator(criteria)).toContainText('No figures from this source are on file for this landfill');
});

test('a plain year keeps the yearly table for every source that does not ask for a list', async ({ page }) => {
  // Sonoma Central has one year of the subpart HH detail: still a row a year, never a list.
  await page.goto('/sites/sonoma-central/');
  await page.locator('#reported summary').click();
  const detail = '#reported [data-source="ghgrp-detail"]';
  await expect(page.locator(`${detail} thead th`).first()).toHaveText('Year');
  await expect(page.locator(`${detail} tbody tr`)).toHaveCount(1);
  await expect(page.locator(`${detail} tbody th`)).toHaveText('2023');
  await expect(page.locator(`${detail} table.year-list`)).toHaveCount(0);
  await expect(page.locator('#reported [data-source="carb-criteria"]')).toContainText('No figures from this source are on file');
});

test("a landfill's SWIS inspections are yearly counts that read 'none listed', never 0, beside its details as of the day read", async ({ page }) => {
  // In the fixture (review copy), Newby Island has five counted years and every detail; Sonoma
  // Central has some details and no counts; Shoreline has nothing from either source.
  const counts = '#reported [data-source="calrecycle-inspections"]';
  const details = '#reported [data-source="calrecycle-site-details"]';
  const row = (year: string) => page.locator(`${counts} tbody tr`).filter({ has: page.getByRole('rowheader', { name: year, exact: true }) });
  const detail = (label: string) => page.locator(`${details} tbody tr`).filter({ has: page.getByRole('rowheader', { name: label, exact: true }) });
  await page.goto('/sites/newby-island/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${counts} h3`)).toHaveText('CalRecycle SWIS, inspections by the local enforcement agency');
  await expect(page.locator(`${counts} tbody th`)).toHaveText(['2025', '2024', '2023', '2022', '2021']); // newest first
  await expect(row('2025').locator('td')).toHaveText(['12', '2', '3', '1']);
  await expect(row('2022').locator('td')).toHaveText(['12', 'none listed', 'none listed', 'none listed']);
  await expect(page.locator(`${counts} caption`)).toContainText('"None listed" means the records list none for that year');
  await expect(page.locator(`${counts} caption`)).toContainText('do not show how one landfill compares with another');
  await expect(page.locator(counts)).toContainText('They are not findings by this project');
  await expect(page.locator(counts)).toContainText('not a survey of methane at the landfill');
  await expect(page.locator(`${counts} a`)).toHaveAttribute('href', /SiteInspection\/Index\//);
  await expect(page.locator(`${details} h3`)).toHaveText('CalRecycle SWIS, landfill details');
  await expect(page.locator(`${details} caption`)).toContainText('As listed on Dec 19, 2026');
  await expect(detail('Operational status').locator('td')).toHaveText('Active');
  await expect(detail('Most waste the permit allows').locator('td')).toHaveText('4,000 tons per day');
  await expect(detail('Area of the site').locator('td')).toHaveText('300.5 acres');
  await expect(page.locator(`${details} a`)).toHaveAttribute('href', /SiteActivity\/Details\//);
  // Facts counted from the inspections follow the inspections' terms: their own list
  const onFile = '#reported [data-source="calrecycle-inspections-on-file"]';
  await expect(page.locator(`${onFile} h3`)).toHaveText('CalRecycle SWIS, inspections on file');
  await expect(page.locator(`${onFile} tbody tr`).filter({ has: page.getByRole('rowheader', { name: 'Inspections of the landfill on file', exact: true }) }).locator('td')).toHaveText('400');
  await expect(page.locator(`${onFile} tbody tr`).filter({ has: page.getByRole('rowheader', { name: 'Newest inspection on file', exact: true }) }).locator('td')).toHaveText('Sep 30, 2026');
  await expect(page.locator(`${details} tbody th`).filter({ hasText: 'on file' })).toHaveCount(0);
  const results = await new AxeBuilder({ page }).include('#reported').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/sonoma-central/');
  await page.locator('#reported summary').click();
  await expect(detail('Capacity remaining').locator('td')).toHaveText('not listed');
  await expect(page.locator(counts)).toContainText('No figures from this source are on file for this landfill');

  await page.goto('/sites/shoreline/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${details} table`)).toHaveCount(0);
});

test("CARB's plume notices are counted by year, with the operator's answers as its own statement", async ({ page }) => {
  // In the fixture, Newby Island has one covered year; Potrero Hills has plumes only in a year
  // not yet covered, so its covered year is a true 0; the dashboard lists nothing at Sonoma
  // Central. The counts are restricted (the source's terms are not settled), so only a review
  // build shows them.
  const carb = '#reported [data-source="carb-calsmp"]';
  await page.goto('/sites/newby-island/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${carb} h3`)).toHaveText("CARB satellite methane programme, plume notices and operators' answers");
  await expect(page.locator(`${carb} thead th`)).toHaveText([
    'Year',
    'Plumes seen by satellite that CARB told the operator about',
    'Of these, the operator reported a repair, done or under way',
    'Of these, the operator reported finding no exceedance',
    'Of these, the operator reported a temporary activity',
    'Of these, no answer from the operator listed yet',
  ]);
  await expect(page.locator(`${carb} tbody th`)).toHaveText(['2025']);
  await expect(page.locator(`${carb} tbody td`)).toHaveText(['3', '1', '1', '0', '1']);
  await expect(page.locator(carb)).toContainText("the operator's own statement to the state. It is not a finding by CARB or by this project");
  await expect(page.locator(`${carb} caption`)).toContainText('not that there was no plume');
  await expect(page.locator(`${carb} caption`)).toContainText('do not show how one landfill compares with another');
  // the provider's plume sizes are never shown, and the section links to CARB, not the provider
  await expect(page.locator(carb)).not.toContainText('kg/hr');
  await expect(page.locator(`${carb} a`)).toHaveAttribute('href', /arb\.ca\.gov\//);
  const results = await new AxeBuilder({ page }).include('#reported').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/potrero-hills/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${carb} tbody td`)).toHaveText(['0', '0', '0', '0', '0']);

  await page.goto('/sites/sonoma-central/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${carb} table`)).toHaveCount(0);
  await expect(page.locator(carb)).toContainText("CARB's dashboard lists no plume at this landfill. That does not mean there was none");
});

test("water-monitoring records are counts of what is on file, with \"none listed\" for a gap", async ({ page }) => {
  // In the fixture, Newby Island has every figure; Sonoma Central lists wells but no PFAS test;
  // Shoreline has no confirmed match, so its page has a note and no table.
  const water = '#reported [data-source="geotracker"]';
  const row = (name: string) => page.locator(`${water} tbody tr`).filter({ has: page.getByRole('rowheader', { name, exact: true }) });
  await page.goto('/sites/newby-island/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${water} h3`)).toHaveText('Water-monitoring records filed with the State Water Board (GeoTracker)');
  await expect(page.locator(water)).toContainText('No test result is shown, and nothing here is compared with any limit or standard');
  await expect(page.locator(`${water} caption`)).toContainText('as read in Dec 2026');
  await expect(page.locator(`${water} caption`)).toContainText('PFAS only');
  await expect(page.locator(`${water} tbody tr`)).toHaveCount(6);
  await expect(row('Case status')).toContainText('Open - Operating');
  await expect(row('Wells and sampling points listed')).toHaveText(/1,234$/);
  await expect(row('Newest year with a PFAS test on file')).toHaveText(/2019$/); // a year, so no comma
  await expect(row('PFAS substances tested for that year')).toHaveText(/24$/);
  await expect(page.locator(`${water} a`)).toHaveText(['land disposal records', 'wells and PFAS tests']);
  await expect(page.locator(`${water} a`).first()).toHaveAttribute('href', /data\.ca\.gov\//);
  const results = await new AxeBuilder({ page }).include('#reported').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/sonoma-central/');
  await page.locator('#reported summary').click();
  await expect(row('Wells and sampling points listed')).toHaveText(/91$/);
  await expect(row('Newest year with a PFAS test on file')).toContainText('none listed');
  await expect(row('PFAS samples on file for that year')).toContainText('none listed');
  await expect(page.locator(`${water} a`)).toHaveText(['land disposal records', 'wells and PFAS tests']);

  await page.goto('/sites/shoreline/');
  await page.locator('#reported summary').click();
  await expect(page.locator(`${water} table`)).toHaveCount(0);
  await expect(page.locator(water)).toContainText('No figures from this source are on file for this landfill');
});

test('figures about the area around a landfill are shown as context, never as its doing', async ({ page }) => {
  // In the fixture, Newby Island has every figure; the state gives Sonoma Central's own tract no
  // score; Kiefer has a provisional outline; Shoreline has nothing on file.
  const ces = '#context [data-source="calenviroscreen"]';
  const row = (name: string) => page.locator(`${ces} tbody tr`).filter({ has: page.getByRole('rowheader', { name, exact: true }) });
  await page.goto('/sites/newby-island/');
  await page.locator('#context summary').click();
  await expect(page.locator('#context [data-testid="context-note"]')).toContainText('not attributed to the landfill');
  await expect(page.locator(`${ces} tbody tr`)).toHaveCount(8);
  await expect(page.locator(`${ces} caption`)).toContainText('version 5.0');
  await expect(row('Census tract the landfill sits in')).toContainText('06085000001'); // a number, not a quantity
  await expect(row('People living in that tract')).toHaveText(/1,500$/);
  await expect(row('CalEnviroScreen overall percentile of that tract')).toHaveText(/61\.5$/);
  await expect(row('Lowest overall percentile among those tracts')).toHaveText(/35$/);
  await expect(page.locator(`${ces} [data-testid="outline-provisional"]`)).toHaveCount(0);
  // context shares no table with emissions figures and carries no good-or-bad colouring
  await expect(page.locator('#reported, #observed').locator('text=CalEnviroScreen')).toHaveCount(0);
  const results = await new AxeBuilder({ page }).include('#context').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/sonoma-central/');
  await page.locator('#context summary').click();
  await expect(row('CalEnviroScreen overall percentile of that tract')).toContainText('no score');
  await expect(row('Highest overall percentile among those tracts')).toHaveText(/18\.5$/);
  await expect(page.locator(`${ces} caption`)).toContainText('It does not mean zero');

  await page.goto('/sites/kiefer/');
  await page.locator('#context summary').click();
  await expect(page.locator(`${ces} [data-testid="outline-provisional"]`)).toContainText('outline is provisional');

  await page.goto('/sites/shoreline/');
  await page.locator('#context summary').click();
  await expect(page.locator(`${ces} table`)).toHaveCount(0);
  await expect(page.locator(ces)).toContainText('No figures from this source are on file for this landfill');
});

test('the nearest air monitors are listed with their distance and year, as context', async ({ page }) => {
  // In the fixture, Newby Island has a monitor for both pollutants, from different years; Sonoma
  // Central has no fine-particle monitor close enough; Kiefer has a provisional outline;
  // Shoreline has no monitor close enough for either.
  const aqs = '#context [data-source="epa-aqs"]';
  const row = (name: string) => page.locator(`${aqs} tbody tr`).filter({ has: page.getByRole('rowheader', { name, exact: true }) });
  await page.goto('/sites/newby-island/');
  await page.locator('#context summary').click();
  await expect(page.locator('#context [data-testid="context-note"]')).toContainText('not attributed to the landfill');
  await expect(page.locator(`${aqs} tbody tr`)).toHaveCount(10);
  await expect(page.locator(`${aqs} caption`)).toContainText('from 2021 to 2025');
  await expect(row('Nearest fine-particle monitor')).toContainText('Sample Street (06-085-9001)');
  await expect(row("Fine-particle monitor: distance from the landfill's outline")).toHaveText(/12\.0 km$/);
  await expect(row('Fine-particle monitor: year of its figure')).toHaveText(/2024$/); // a year, not a quantity
  await expect(row('Fine-particle monitor: days measured in that year')).toHaveText(/355$/);
  await expect(row('Fine particles (PM2.5) at that monitor, average over that year')).toHaveText(/8\.0 µg\/m³$/);
  await expect(row('Nitrogen dioxide monitor: year of its figure')).toHaveText(/2022$/);
  await expect(row('Nitrogen dioxide (NO2) at that monitor, average over that year')).toHaveText(/9\.5 ppb$/);
  await expect(page.locator(`${aqs} [data-testid="outline-provisional"]`)).toHaveCount(0);
  // a reading at a monitor is never placed among the landfill's own figures (the landfill's own
  // water-monitoring records may say "monitoring")
  await expect(page.locator('#reported, #observed').getByText(/\bmonitors?\b/i)).toHaveCount(0);
  const results = await new AxeBuilder({ page }).include('#context').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/sonoma-central/');
  await page.locator('#context summary').click();
  await expect(row('Nearest fine-particle monitor')).toContainText('none close enough');
  await expect(row('Nearest nitrogen dioxide monitor')).toContainText('Example Avenue (06-097-9002)');
  await expect(page.locator(`${aqs} caption`)).toContainText('It is not a reading');

  await page.goto('/sites/kiefer/');
  await page.locator('#context summary').click();
  await expect(page.locator(`${aqs} [data-testid="outline-provisional"]`)).toContainText('distances given here may change');

  await page.goto('/sites/shoreline/');
  await page.locator('#context summary').click();
  await expect(page.locator(`${aqs} table`)).toHaveCount(0);
  await expect(page.locator(`${aqs} [data-testid="context-none"]`)).toContainText('No monitor close enough to this landfill');
});

test("EPA's index for the landfill's county is shown as the whole county's air, with no band names", async ({ page }) => {
  // In the fixture, Newby Island's county is listed for 2024 and Sonoma Central's for 2025;
  // Potrero Hills' county has no row in the years searched; Kiefer has a provisional outline,
  // which the county does not depend on; Shoreline has nothing on file.
  const aqi = '#context [data-source="epa-aqi"]';
  const row = (name: string) => page.locator(`${aqi} tbody tr`).filter({ has: page.getByRole('rowheader', { name, exact: true }) });
  // EPA's names for its bands of the index, and words that say what a level means for people
  const banned = /\b(good|moderate|sensitive|unhealthy|healthy|hazardous|safe|unsafe|health|clean|cleaner|poor|better|worse)\b/i;
  await page.goto('/sites/newby-island/');
  await page.locator('#context summary').click();
  await expect(page.locator('#context [data-testid="context-note"]')).toContainText('not attributed to the landfill');
  await expect(page.locator(`${aqi} tbody tr`)).toHaveCount(11);
  await expect(page.locator(`${aqi} caption`)).toContainText('the whole county the landfill is in');
  await expect(page.locator(`${aqi} caption`)).toContainText('from 2021 to 2025');
  await expect(row('County the landfill is in')).toContainText('Santa Clara County');
  await expect(row("Year of the county's figures")).toHaveText(/2024$/); // a year, not a quantity
  await expect(row('Median daily index value')).toHaveText(/45$/);
  await expect(row('Days fine particles (PM2.5) set the index')).toHaveText(/320$/);
  await expect(row('Days carbon monoxide (CO) set the index')).toHaveText(/0$/);
  await expect(page.locator(aqi)).toContainText("the county's air from every source");
  expect(await page.locator(aqi).innerText()).not.toMatch(banned);
  await expect(page.locator(`${aqi} [data-testid="context-gap"]`)).toHaveCount(0);
  // the county's figures are never placed among the landfill's own figures
  await expect(page.locator('#reported, #observed').locator('text=index value')).toHaveCount(0);
  const results = await new AxeBuilder({ page }).include('#context').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/sonoma-central/');
  await page.locator('#context summary').click();
  await expect(row("Year of the county's figures")).toHaveText(/2025$/);
  await expect(row('Days coarser particles (PM10) set the index')).toHaveText(/365$/);

  await page.goto('/sites/potrero-hills/');
  await page.locator('#context summary').click();
  await expect(row('County the landfill is in')).toContainText('Solano County');
  await expect(row('Median daily index value')).toContainText('not listed');
  await expect(row("Year of the county's figures")).toContainText('not listed');
  await expect(page.locator(`${aqi} [data-testid="context-gap"]`)).toContainText("EPA's file has no index row for Solano County");
  expect(await page.locator(aqi).innerText()).not.toMatch(banned);

  await page.goto('/sites/kiefer/');
  await page.locator('#context summary').click();
  await expect(row('County the landfill is in')).toContainText('Sacramento County');
  await expect(page.locator(`${aqi} [data-testid="outline-provisional"]`)).toHaveCount(0);

  await page.goto('/sites/shoreline/');
  await page.locator('#context summary').click();
  await expect(page.locator(`${aqi} table`)).toHaveCount(0);
  await expect(page.locator(`${aqi} [data-testid="context-none"]`)).toContainText("No figures from EPA's county file");
});

test("Climate TRACE's model of a landfill has its own section, apart from the estimate and the area around it", async ({ page }) => {
  // In the fixture, Newby Island is matched to a made-up Climate TRACE record with every figure;
  // Kiefer's outline is provisional and its record gives no confidence label; Shoreline has no
  // match. The rows are restricted, so this section appears in the review build only.
  const ct = '#modelled [data-source="climate-trace"]';
  const row = (name: string) => page.locator(`${ct} tbody tr`).filter({ has: page.getByRole('rowheader', { name, exact: true }) });
  await page.goto('/sites/newby-island/');
  await page.locator('#modelled summary').click();
  await expect(page.locator('#modelled summary')).toHaveText("Another group's model of this landfill");
  await expect(page.locator(`${ct} [data-testid="modelled-note"]`)).toContainText('not measurements and not this project');
  await expect(page.locator(`${ct} caption`)).toContainText('2025');
  await expect(page.locator(`${ct} caption`)).toContainText('v9.9.9');
  await expect(row('Methane, modelled by Climate TRACE')).toHaveText(/12,346 t\/yr$/);
  await expect(row("Climate TRACE's confidence in its methane figure")).toHaveText(/high$/);
  await expect(row('Fine particles (PM2.5), modelled by Climate TRACE')).toHaveText(/0\.0183 t\/yr$/); // never rounded to 0
  await expect(page.locator(`${ct} [data-testid="modelled-credit"]`)).toContainText('CC BY 4.0');
  // the licence asks for a link to itself beside the credit
  await expect(page.locator(`${ct} [data-testid="modelled-credit"]`).getByRole('link', { name: 'Creative Commons Attribution 4.0' }))
    .toHaveAttribute('href', 'https://creativecommons.org/licenses/by/4.0/');
  await expect(page.locator(ct).getByRole('link', { name: "The landfill's page at Climate TRACE" }))
    .toHaveAttribute('href', /climatetrace\.org\/explore\/.*asset=90000001/);
  await expect(page.locator(`${ct} [data-testid="outline-provisional"]`)).toHaveCount(0);
  // the model's figures sit in no other section and in no table of the landfill's own figures
  await expect(page.locator('#context [data-source="climate-trace"]')).toHaveCount(0);
  await expect(page.locator('#reported, #observed, #estimate').locator('text=Climate TRACE')).toHaveCount(0);
  const results = await new AxeBuilder({ page }).include('#modelled').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/kiefer/');
  await page.locator('#modelled summary').click();
  await expect(row("Climate TRACE's confidence in its methane figure")).toContainText('not listed');
  await expect(page.locator(`${ct} [data-testid="outline-provisional"]`)).toContainText('provisional');

  await page.goto('/sites/shoreline/');
  await page.locator('#modelled summary').click();
  await expect(page.locator(`${ct} table`)).toHaveCount(0);
  await expect(page.locator(`${ct} [data-testid="modelled-none"]`)).toContainText('No Climate TRACE record has been matched');
});

test('flights that measured the whole landfill have their own section, apart from the estimate', async ({ page }) => {
  // In the fixture, Newby Island has made-up flights in both sources, one of them below zero and
  // one that gives no figure; Sonoma Central has a single flight; Shoreline has none. The reports'
  // rows are restricted, so their list appears in the review build only.
  const open = '#flights [data-source="guha-2020-flights"]';
  const reports = '#flights [data-source="carb-flights"]';
  await page.goto('/sites/newby-island/');
  await page.locator('#flights summary').click();
  await expect(page.locator('#flights summary')).toHaveText('Flights that measured the whole landfill');
  await expect(page.locator(`${open} [data-testid="flights-caveat"]`)).toContainText('not comparable one to one');
  await expect(page.locator(`${open} [data-testid="flights-together"]`))
    .toHaveText('3 flights, in 2016, 2017, and 2018. The middle value is 2,345 kg/hr, and the flights range from 1,234 to 4,321 kg/hr.');
  await expect(page.locator(`${open} tbody tr`)).toHaveCount(3);
  await expect(page.locator(`${open} tbody tr`).first()).toContainText('Jul 8, 2018');
  await expect(page.locator(`${open} tbody tr`).first().getByRole('link', { name: 'Guha et al. 2020' })).toHaveAttribute('href', /flights\.pdf$/);
  await expect(page.locator(`${open} [data-testid="flights-unchecked"]`)).toContainText('not yet been checked by hand');
  await expect(page.locator(`${open} [data-testid="flights-credit"]`).getByRole('link', { name: 'Creative Commons Attribution-NonCommercial 4.0' }))
    .toHaveAttribute('href', 'https://creativecommons.org/licenses/by-nc/4.0/');
  await expect(page.locator(`${open} [data-testid="flights-unusable"]`)).toHaveCount(0);
  await expect(page.locator(`${reports} tbody tr`).filter({ hasText: 'Feb 3, 2020' })).toContainText('-12');
  await expect(page.locator(`${reports} caption`)).toContainText('too small for this method to detect');
  await expect(page.locator(`${open} caption`)).not.toContainText('below zero');
  await expect(page.locator(`${reports} tbody tr`).filter({ hasText: 'Jan 2, 2021' })).toContainText('a likely underestimate');
  await expect(page.locator(`${reports} [data-testid="flights-unusable"]`)).toContainText('1 more flight is left out');
  // the flights sit in no other section
  await expect(page.locator('#context, #observed, #reported').locator('[data-source$="-flights"]')).toHaveCount(0);
  const results = await new AxeBuilder({ page }).include('#flights').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/sonoma-central/');
  await page.locator('#flights summary').click();
  await expect(page.locator(`${open} [data-testid="flights-together"]`)).toHaveText('1 flight, in 2018.');

  await page.goto('/sites/shoreline/');
  await page.locator('#flights summary').click();
  await expect(page.locator(`${open} [data-testid="flights-none"]`)).toHaveText('This study did not fly around this landfill.');
  await expect(page.locator(`${open} table`)).toHaveCount(0);
});

test('the published table of plume flights has its own section, apart from the estimate', async ({ page }) => {
  // In the fixture, Newby Island has made-up figures, Potrero Hills has days but no rate, and
  // Shoreline is not in the table. The rows are restricted, so the section is in the review build only.
  const table = '#published-flights [data-source="cusworth-2024-flights"]';
  await page.goto('/sites/newby-island/');
  await page.locator('#published-flights summary').click();
  await expect(page.locator('#published-flights summary')).toHaveText("A published study's plume flights");
  await expect(page.locator(`${table} [data-testid="published-flights-note"]`)).toContainText('not extra passes');
  await expect(page.locator(`${table} dd`)).toHaveText(['9', '8', '5,432 kg/hr', '1,235 kg/hr']);
  await expect(page.locator(table)).toContainText("not the landfill's total");
  await expect(page.locator(`${table} [data-testid="published-flights-credit"]`).getByRole('link')).toHaveAttribute('href', 'https://doi.org/10.23719/1531980');
  // the figures sit in no other section
  await expect(page.locator('#context, #observed, #reported, #flights').locator('[data-source="cusworth-2024-flights"]')).toHaveCount(0);
  const results = await new AxeBuilder({ page }).include('#published-flights').withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(results.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? '')).map((v) => v.id)).toEqual([]);

  await page.goto('/sites/potrero-hills/');
  await page.locator('#published-flights summary').click();
  await expect(page.locator(`${table} dd`)).toHaveText(['3', '2', 'not listed', 'not listed']);

  await page.goto('/sites/shoreline/');
  await page.locator('#published-flights summary').click();
  await expect(page.locator(`${table} [data-testid="published-flights-none"]`)).toContainText('may have been flown over with no plume seen');
  await expect(page.locator(`${table} dl`)).toHaveCount(0);
});
