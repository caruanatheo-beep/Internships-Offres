"""Exercise the public filter menus in Chromium with synthetic offers only."""
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1] / 'deploy/github-pages/site'
if (ROOT.parents[2] / 'Internships' / 'deploy/github-pages/site').is_dir():
    ROOT = ROOT.parents[2] / 'Internships' / 'deploy/github-pages/site'
BASE = 'https://marketdesk.test/'


@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        yield browser
        browser.close()


@pytest.fixture
def screen(browser):
    today = datetime.now(ZoneInfo('Europe/Paris')).date()
    def offer(title, family, start, published, kind, categories):
        return dict(title=title, company='Banque Test', location='Paris', family=family,
                    kind=kind, categories=categories, start=start, start_month=start,
                    published=str(published), date_label='Publication test', logo='',
                    url='https://careers.example.com/'+family.replace(' ','-'))
    data = {'offers':[
        offer('Assistant Sales','Sales','2027-04',today,'Stage',['Stages Paris']),
        offer('Portfolio Graduate','Asset Management','2027-06',today-timedelta(days=20),'Graduate',['Graduate'])],
        'sources':{'checked':1,'unavailable':0,'retained':0},'updated':datetime.now().astimezone().isoformat()}
    page = browser.new_page(viewport={'width':1440,'height':1000})
    page.clock.install()
    errors = []
    page.on('pageerror',lambda error:errors.append(str(error)))
    def route(request):
        name=request.request.url.removeprefix(BASE).split('?')[0] or 'index.html'
        if name=='offers.json':
            request.fulfill(body=json.dumps(data),content_type='application/json')
        elif name in {'index.html','site.css','app.js','sources.js','marketdesk-icon.svg'}:
            mime={'html':'text/html','css':'text/css','js':'application/javascript','svg':'image/svg+xml'}
            request.fulfill(body=(ROOT/name).read_bytes(),content_type=mime[name.rsplit('.',1)[1]])
        else:
            request.abort()
    page.route(BASE+'**',route)
    page.goto(BASE,wait_until='networkidle')
    page.locator('.card').first.wait_for()
    yield page,data
    assert not errors,errors
    page.close()


def choose(page,field,text):
    page.locator('#'+field+'-trigger').click()
    page.locator('#'+field+'-menu .filter-option:visible',has=page.get_by_text(text,exact=True)).click()


def label(page,field):
    return page.locator('#'+field+'-trigger').inner_text().strip()


def test_click_selection_reset_and_contract_are_connected_to_offers(screen):
    page,_=screen
    assert page.get_by_role('combobox').count()==5
    choose(page,'family','Sales')
    assert page.locator('.card').count()==1
    assert page.locator('.card h3').inner_text()=='Assistant Sales'
    assert page.locator('#family-trigger').get_attribute('aria-expanded')=='false'
    assert page.locator('#family-trigger').inner_text()=='Sales'
    choose(page,'family','Tous les métiers')
    assert page.locator('.card').count()==2
    choose(page,'category','Graduate / Junior')
    assert page.locator('.card h3').inner_text()=='Portfolio Graduate'


def test_keyboard_selection_escape_tab_and_typeahead(screen):
    page,_=screen
    trigger=page.locator('#family-trigger')
    trigger.focus();trigger.press('ArrowDown');trigger.press('End');trigger.press('Enter')
    assert page.locator('.card h3').inner_text()=='Assistant Sales'
    trigger.press('ArrowUp');trigger.press('Home');trigger.press('Escape')
    assert label(page,'family')=='Sales'
    assert trigger.get_attribute('aria-activedescendant') is None
    trigger.press('Enter');trigger.press('Home');trigger.press('Enter')
    assert page.locator('.card').count()==2
    trigger.press('a');trigger.press('Enter')
    assert page.locator('.card h3').inner_text()=='Portfolio Graduate'
    trigger.press('Enter');trigger.press('Tab')
    assert trigger.get_attribute('aria-expanded')=='false'
    assert page.locator('#period-trigger').evaluate('(element)=>element===document.activeElement')


def test_only_one_menu_and_outside_click_closes_it(screen):
    page,_=screen
    page.locator('#family-trigger').click()
    page.locator('#category-trigger').click()
    assert page.locator('[role="listbox"]:visible').count()==1
    assert page.locator('#family-trigger').get_attribute('aria-expanded')=='false'
    page.locator('#count').click()
    assert page.locator('[role="listbox"][aria-label="Métier"]').evaluate('el => el.closest(".filter-menu").getAnimations().length>0||el.closest(".filter-menu").hidden')
    assert page.locator('#category-trigger').get_attribute('aria-expanded')=='false'


def test_dynamic_start_dates_and_publication_filter(screen):
    page,_=screen
    choose(page,'start','Dès juin 2027')
    assert page.locator('.card h3').inner_text()=='Portfolio Graduate'
    choose(page,'start','Tous les débuts')
    choose(page,'period','Aujourd’hui')
    assert page.locator('.card h3').inner_text()=='Assistant Sales'
    choose(page,'period','Toutes les dates')
    assert page.locator('.card').count()==2


def test_reloading_data_preserves_selection_or_falls_back_when_removed(screen):
    page,data=screen
    choose(page,'family','Sales')
    page.evaluate('load()')
    assert page.locator('#family-trigger').inner_text()=='Sales'
    assert page.locator('.card').count()==1
    data['offers']=data['offers'][1:]
    page.evaluate('load()')
    assert label(page,'family')=='Métier'
    assert page.locator('.card h3').inner_text()=='Portfolio Graduate'


@pytest.mark.parametrize('width', [1440, 760, 320])
def test_offer_cards_keep_the_same_height_with_long_fields(screen, width):
    page, data = screen
    page.set_viewport_size({'width': width, 'height': 900})
    long_title = (
        'Assistant produits financiers et coordination internationale en gestion d’actifs '
        'pour les clients institutionnels européens'
    )
    short, long = data['offers'][0], dict(data['offers'][1], title=long_title)
    locations = 'Aarhus · Danemark / Budapest · Hongrie / Dubaï · Émirats arabes unis / Londres · Royaume-Uni / Paris · France / Zurich · Suisse'
    multi_city = dict(short, title='Internship, Quantitative Research and Trading',
                      company='Qube Research & Technologies', location=locations)
    data['offers'] = [short, long, short, short, long, long, multi_city]
    page.evaluate('load()')
    cards = page.locator('.card')
    heights = cards.evaluate_all('(cards) => cards.map(card => card.offsetHeight)')
    assert len(set(heights)) == 1
    assert cards.first.locator('h3').evaluate(
        'h => h.offsetHeight === 2 * parseFloat(getComputedStyle(h).lineHeight)'
    )
    for selector in ('.logo', '.kind', 'h3', '.fact-location', '.fact-start'):
        offsets = cards.evaluate_all('''(cards, selector) => cards.map(card =>
            card.querySelector(selector).getBoundingClientRect().top - card.getBoundingClientRect().top
        )''', selector)
        assert max(offsets) - min(offsets) <= 1
    location = cards.last.locator('.location')
    assert location.evaluate('el => el.scrollWidth > el.clientWidth && el.clientWidth > 0')
    assert location.get_attribute('title') == locations
    assert cards.last.locator('.fact-start').evaluate('''start => {
        const date = start.getBoundingClientRect();
        const location = start.previousElementSibling.getBoundingClientRect();
        const card = start.closest('.card').getBoundingClientRect();
        return date.right <= card.right && location.right <= card.right && date.top >= location.bottom - 1;
    }''')
    facts = cards.first.locator('.fact').all_inner_texts()
    assert [' '.join(text.split()) for text in facts] == ['Paris', 'Début : 2027-04']


@pytest.mark.parametrize('motion', ['no-preference', 'reduce'])
def test_offer_hover_respects_reduced_motion(screen, motion):
    page, _ = screen
    page.emulate_media(reduced_motion=motion)
    card = page.locator('.card').first
    card.hover()
    offset = card.evaluate('''card => {
        card.getAnimations().forEach(animation => animation.finish());
        const transform = getComputedStyle(card).transform;
        return transform === 'none' ? 0 : new DOMMatrixReadOnly(transform).m42;
    }''')
    assert offset == (-2 if motion == 'no-preference' else 0)


@pytest.mark.parametrize('motion', ['no-preference', 'reduce'])
def test_filter_motion_respects_user_preference_and_does_not_animate_typing(screen, motion):
    page, _ = screen
    page.emulate_media(reduced_motion=motion)
    result = page.evaluate('''() => {
        document.querySelector('#family-trigger').click();
        const menu = document.querySelector('#family-menu');
        const menuAnimation = menu.getAnimations().length;
        [...menu.querySelectorAll('.filter-option')].find(option => option.firstElementChild.textContent === 'Sales').click();
        const grid = document.querySelector('#offers');
        const filterAnimation = grid.getAnimations().length;
        const search = document.querySelector('#search');
        search.value = 'Sales';
        search.dispatchEvent(new Event('input'));
        return {menuAnimation, filterAnimation, typingAnimation: grid.getAnimations().length};
    }''')
    moving = int(motion == 'no-preference')
    assert result == {'menuAnimation': moving, 'filterAnimation': moving, 'typingAnimation': 0}
    assert page.locator('.card h3').inner_text() == 'Assistant Sales'
    # The panel really goes away once its exit has played, and can be reopened at once.
    page.locator('#family-menu').wait_for(state='hidden')
    page.locator('#family-trigger').click(); page.locator('#family-trigger').click(); page.locator('#family-trigger').click()
    page.locator('#family-menu').wait_for(state='visible')
    assert page.locator('#family-trigger').get_attribute('aria-expanded') == 'true'


def test_visible_page_automatically_updates_timestamp_and_keeps_filters(screen):
    page,data=screen
    choose(page,'family','Sales')
    data['offers'][0]['title']='Nouvelle publication Sales'
    data['updated']='2026-11-17T17:54:00+00:00'
    page.clock.fast_forward(5*60*1000)
    page.get_by_role('heading',name='Nouvelle publication Sales',exact=True).wait_for()
    assert page.locator('#family-trigger').inner_text()=='Sales'
    assert '18:54' in page.locator('#updated').inner_text()


def test_hidden_page_waits_for_return_before_fetching_new_data(screen):
    page,data=screen
    calls=[]
    def respond(route):
        calls.append(route.request.url)
        route.fulfill(body=json.dumps(data),content_type='application/json')
    page.route(BASE+'offers.json',respond)
    page.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:true})")
    data['offers'][0]['title']='Publication au retour'
    page.clock.fast_forward(5*60*1000)
    assert not calls
    page.evaluate("""Object.defineProperty(document,'hidden',{configurable:true,value:false});
        document.dispatchEvent(new Event('visibilitychange'));""")
    page.get_by_role('heading',name='Publication au retour',exact=True).wait_for()
    assert len(calls)==1


def test_browser_back_forward_cache_restoration_refreshes_data(screen):
    page,data=screen
    data['offers'][0]['title']='Publication après restauration'
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}))")
    page.get_by_role('heading',name='Publication après restauration',exact=True).wait_for()


@pytest.mark.parametrize('width,height',[(390,500),(1024,420)])
def test_date_menu_fits_short_viewport_and_keyboard_scrolls_options(screen,width,height):
    page,data=screen
    base=data['offers'][0]
    data['offers']=[dict(base,start_month=f'2027-{month:02}',url=f'https://careers.example.com/{month}') for month in range(1,13)]
    page.emulate_media(reduced_motion='reduce')
    page.set_viewport_size({'width':width,'height':height})
    page.evaluate('load()')
    trigger=page.locator('#start-trigger')
    trigger.click()
    menu=page.locator('#start-menu')
    box=menu.bounding_box()
    assert box['y']>=0 and box['y']+box['height']<=height
    assert box['x']>=0 and box['x']+box['width']<=width
    trigger.press('End')
    active=trigger.get_attribute('aria-activedescendant')
    option=page.locator('#'+active).bounding_box()
    assert option['y']>=box['y'] and option['y']+option['height']<=box['y']+box['height']
    trigger.press('Escape')
    assert menu.is_hidden()


def test_popup_hover_does_not_scroll_page(screen):
    page,_=screen
    page.locator('#family-trigger').click()
    before=page.evaluate('window.scrollY')
    page.locator('#family-menu').get_by_text('Sales',exact=True).hover()
    assert page.evaluate('window.scrollY')==before


def test_location_search_accepts_normalized_and_original_city_names(screen):
    page,data=screen
    data['offers'][0].update(location='Londres · Royaume-Uni',location_source='London, GBR')
    page.evaluate('load()')
    for query in ['London','Londres','Royaume-Uni']:
        page.locator('#search').fill(query)
        assert page.locator('.card h3').inner_text()=='Assistant Sales'
        assert page.locator('.location').inner_text()=='Londres · Royaume-Uni'


def test_filters_are_shareable_removable_and_restored_from_the_url(screen):
    page,_=screen
    assert page.locator('#reset').is_hidden()
    choose(page,'family','Sales')
    page.locator('#search').fill('assistant')
    page.locator('[data-sort="recent"]').click()
    url=page.url
    assert 'metier=Sales' in url and 'q=assistant' in url and 'tri=recent' in url
    page.goto(url,wait_until='networkidle')
    page.locator('.card').first.wait_for()
    assert label(page,'family')=='Sales'
    assert page.locator('#search').input_value()=='assistant'
    assert page.locator('[data-sort="recent"]').get_attribute('aria-pressed')=='true'
    choose(page,'family','Tous les métiers')
    assert page.locator('.card').count()==1 and 'metier=' not in page.url
    page.locator('#reset').click()
    assert page.locator('#reset').is_hidden() and page.locator('#search').input_value()==''
    assert page.locator('.card').count()==2


@pytest.mark.parametrize('old,place',[('Stages+Paris','Paris'),('Stages+International','Lieu')])
def test_links_shared_with_the_former_contract_names_still_work(screen,old,place):
    page,_=screen
    page.goto(BASE+'?contrat='+old,wait_until='networkidle')
    page.locator('.card').first.wait_for()
    assert label(page,'category')=='Stages'
    assert label(page,'place') in {place,'Lieu'}
    assert page.locator('.card h3').inner_text()=='Assistant Sales'


def test_load_more_replaces_pagination(screen):
    page,data=screen
    base=data['offers'][0]
    data['offers']=[dict(base,title=f'Offre {i}',url=f'https://careers.example.com/{i}') for i in range(130)]
    page.evaluate('load()')
    assert page.locator('.card').count()==60
    assert page.locator('#count').inner_text()=='130 offres'
    page.locator('#more').click()
    assert page.locator('.card').count()==120
    page.locator('#more').click()
    assert page.locator('.card').count()==130 and page.locator('#more').is_hidden()


def test_trailing_variants_are_grouped_without_losing_links(screen):
    page,data=screen
    base=data['offers'][0]
    data['offers']=[dict(base,title=f'Sales Programme (May class, {lang} Speaker)',url=f'https://careers.example.com/{lang}')
                    for lang in ('Thai','Japanese','Tagalog')]+[dict(base,title='Sales Programme (Equities) Paris desk',url='https://careers.example.com/other')]
    page.evaluate('load()')
    cards=page.locator('.card')
    assert cards.count()==2
    grouped=cards.first
    assert grouped.locator('h3').inner_text()=='Sales Programme'
    grouped.locator('.card-variants summary').click()
    links=grouped.locator('.card-variants a')
    assert links.count()==3 and links.first.inner_text()=='May class, Thai Speaker'
    assert links.last.get_attribute('href')=='https://careers.example.com/Tagalog'
    page.keyboard.press('Escape')
    assert links.first.is_hidden()


def test_relative_dates_flag_new_offers(screen):
    page,_=screen
    dates=page.locator('.card .date')
    assert dates.first.inner_text()=='Nouveau · aujourd’hui'
    assert 'is-new' in dates.first.get_attribute('class')
    assert dates.last.inner_text()=='Il y a 20 j'
    assert dates.last.get_attribute('title')=='Publication test'


@pytest.mark.parametrize('width',[320,390,768,1440])
def test_five_filters_are_visible_and_only_the_bar_follows_the_scroll(screen,width):
    page,data=screen
    base=data['offers'][0]
    data['offers']=[dict(base,title=f'Offre {i}',url=f'https://careers.example.com/{i}') for i in range(60)]
    page.set_viewport_size({'width':width,'height':844})
    page.evaluate('load()')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    triggers=page.locator('.filter-trigger')
    assert [text.strip() for text in triggers.all_inner_texts()]==['Contrat','Lieu','Métier','Publication','Début']
    for box in [trigger.bounding_box() for trigger in triggers.all()]:
        assert box['x']>=0 and box['x']+box['width']<=width and box['height']>=42
    page.evaluate('window.scrollTo(0,1200)')
    assert page.locator('.masthead').bounding_box()['y']<-100
    assert 0<=page.locator('.filter-bar').bounding_box()['y']<=12


def test_phone_list_rises_from_the_bottom_and_closes_on_the_veil(screen):
    page,_=screen
    page.emulate_media(reduced_motion='reduce')
    page.set_viewport_size({'width':390,'height':844})
    page.locator('#family-trigger').click()
    box=page.locator('#family-menu').bounding_box()
    assert (box['x'],box['width'],round(box['y']+box['height']))==(0,390,844)
    page.mouse.click(195,200)
    assert page.locator('#family-menu').is_hidden() and page.locator('#menu-veil').is_hidden()
    choose(page,'family','Sales')
    assert page.locator('.card').count()==1 and page.evaluate("!document.body.classList.contains('menu-open')")


def menu_rows(page,field):
    return [' '.join(text.split()) for text in page.locator('#'+field+'-menu .filter-option:visible').all_inner_texts()]


def test_place_filter_groups_cities_under_countries_and_is_shareable(screen):
    page,data=screen
    base=data['offers'][0]
    rows=[('Paris · France',3),('Montrouge · France',2),('Londres · Royaume-Uni',2),('Singapour',2),('Hong Kong / Japon',1),
          ('Paris 8e · France / Londres · Royaume-Uni',1),('Lyon · France',1),('Non précisé',1)]
    data['offers']=[dict(base,title=f'{loc} {i}',location=loc,url=f'https://careers.example.com/{n}-{i}')
                    for n,(loc,count) in enumerate(rows) for i in range(count)]
    page.evaluate('load()')
    page.locator('#place-trigger').click()
    assert menu_rows(page,'place')==['Tous les lieux 13','France 7','Paris 4','Montrouge 2','Royaume-Uni 3','Singapour 2','Hong Kong 1','Japon 1']
    # A city with one offer is reachable through the search field of the panel.
    page.keyboard.type('lyo')
    assert menu_rows(page,'place')==['Lyon 1']
    page.keyboard.press('Enter')
    assert label(page,'place')=='Lyon' and page.locator('.card').count()==1
    choose(page,'place','Paris')
    assert page.locator('.card').count()==4 and 'lieu=c%3AParis' in page.url
    choose(page,'place','Royaume-Uni')
    assert page.locator('.card').count()==3


def test_menu_numbers_always_match_the_list_and_places_stay_in_one_filter(screen):
    page,data=screen
    base=data['offers'][0]; combos=[('Stage','Sales','Paris · France'),('Stage','Quant','Hong Kong'),('Graduate','Sales','Hong Kong'),
                                    ('VIE','Quant','Hong Kong / Singapour'),('Graduate','Quant','New York · États-Unis')]
    data['offers']=[dict(base,kind=kind,family=family,location=place,title=f'Programme {n} (Class {variant})',url=f'https://careers.example.com/{n}-{variant}')
                    for n,(kind,family,place) in enumerate(combos) for variant in 'AB']
    page.emulate_media(reduced_motion='reduce')
    page.evaluate('load()')
    seen={}
    for prior in (None,('category','Graduate / Junior'),('place','Hong Kong')):
        if prior: choose(page,*prior)
        for field in ('category','place','family'):
            if prior and field==prior[0]: continue
            page.locator('#'+field+'-trigger').click()
            rows=[row.rsplit(' ',1) for row in menu_rows(page,field)]
            page.keyboard.press('Escape')
            seen.setdefault(field,set()).update(name for name,_ in rows)
            for name,count in rows:
                choose(page,field,name)
                assert page.locator('.card').count()==int(count),(prior,field,name)
            choose(page,field,rows[0][0])
        page.locator('#reset').click() if prior else None
    assert not seen['category']&seen['place'] and not seen['family']&seen['place']
    assert not [name for name in seen['category']|seen['family'] if 'Paris' in name or 'International' in name]


def test_switching_filters_moves_the_panel_without_leaving_a_second_one(screen):
    page,_=screen
    page.locator('#category-trigger').click()
    page.locator('#start-trigger').click()
    assert page.locator('.filter-menu:visible').count()==1
    assert page.locator('#start-menu').evaluate('el => el.getAnimations()[0].effect.getKeyframes()[0].transform.startsWith("translateX(-")')
    page.locator('#start-trigger').click()
    page.locator('#start-menu').wait_for(state='hidden')
    assert page.locator('.filter-menu:visible').count()==0


def test_phone_cards_show_city_only_and_unknown_start_is_explicit(screen):
    page,data=screen
    data['offers'][0].update(location='Londres · Royaume-Uni / Paris · France',start='Non précisé')
    page.evaluate('load()')
    location=page.locator('.card .location').first
    assert location.inner_text()=='Londres · Royaume-Uni / Paris · France'
    assert page.locator('.card .start').first.inner_text()=='à confirmer'
    page.set_viewport_size({'width':390,'height':844})
    assert location.inner_text()=='Londres / Paris'
    assert location.get_attribute('title')=='Londres · Royaume-Uni / Paris · France'


@pytest.mark.parametrize('scheme',['light','dark'])
@pytest.mark.parametrize('width,columns',[(320,1),(390,1),(768,2),(1024,3),(1440,3),(1920,3)])
def test_cards_share_one_height_and_keep_their_content_inside(screen,width,columns,scheme):
    page,data=screen
    base=data['offers'][0]
    long=dict(title='Global Markets Sales and Trading Internship with a very long programme name '*2,
              company='Banque de Test Corporate & Investment Bank International',
              location='New York · États-Unis / Londres · Royaume-Uni',start='3e trimestre 2027')
    data['offers']=[dict(base,**(long if i%2 else {}),url=f'https://careers.example.com/{i}') for i in range(8)]
    data['offers']+=[dict(base,company='Autre',title=f'Sales Programme (May class, {lang} Speaker)',url=f'https://careers.example.com/{lang}')
                     for lang in ('Thai','Japanese')]
    page.emulate_media(color_scheme=scheme)
    page.set_viewport_size({'width':width,'height':900})
    page.evaluate('load()')
    page.locator('.card-variants:not([hidden])').wait_for()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    report=page.locator('.card').evaluate_all("""cards => ({
      heights:[...new Set(cards.map(card => card.offsetHeight))],
      columns:new Set(cards.map(card => card.offsetLeft)).size,
      papers:[...new Set(cards.map(card => getComputedStyle(card).backgroundColor))],
      clashes:cards.flatMap(card => {
        const outer=card.getBoundingClientRect();
        const boxes=[...card.querySelectorAll('.logo,.kind,.company,.family,.date,h3,.fact-location,.fact-start,summary')]
          // A desk that does not fit wraps below the visible line of the employer row.
          .filter(node => node.className!=='family'||node.offsetTop<card.querySelector('.card-team').offsetTop+20)
          .map(node => [node.className||node.tagName,node.getBoundingClientRect()]).filter(([,box]) => box.width&&box.height);
        const out=boxes.filter(([,box]) => box.left<outer.left||box.right>outer.right+.5||box.top<outer.top||box.bottom>outer.bottom+.5).map(([name]) => name+' outside');
        for (const [i,[name,a]] of boxes.entries()) for (const [other,b] of boxes.slice(i+1))
          if (a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-1&&b.top<a.bottom-1) out.push(name+' over '+other);
        return out;
      })})""")
    assert len(report['heights'])==1,report
    assert report['columns']==columns
    assert not report['clashes'],report['clashes']
    # The desk sits on the employer's baseline and is clearly lighter.
    assert page.locator('.card').evaluate_all('''cards => cards.every(card => {
      const base=node => {const mark=document.createElement('span');mark.style.cssText='display:inline-block;width:0;height:0';
        node.prepend(mark);const y=mark.getBoundingClientRect().bottom;mark.remove();return y};
      const [company,family]=[card.querySelector('.company'),card.querySelector('.family')];
      return family.offsetTop>=card.querySelector('.card-team').offsetTop+20
        || Math.abs(base(company)-base(family))<.6&&getComputedStyle(company).fontWeight-getComputedStyle(family).fontWeight>=200;
    })''')
    # Logo above contract type, both centred on the side band.
    assert page.locator('.card').evaluate_all('''cards => cards.every(card => {
      const [outer,kind,logo]=[card,card.querySelector('.kind'),card.querySelector('.logo')].map(node => node.getBoundingClientRect());
      return logo.bottom<=kind.top&&Math.abs((logo.left+logo.right)-(kind.left+kind.right))<=2&&kind.right-outer.left<=78;
    })''')


@pytest.mark.parametrize('scheme',['light','dark'])
def test_bands_tell_employers_apart_and_react_to_hover(screen,scheme):
    page,data=screen
    base=data['offers'][0]
    names=['Goldman Sachs','Bloomberg','J.P. Morgan','Point72','Lazard','Employeur sans logo']
    data['offers']=[dict(base,company=name,logo='',title=f'Offer {i}',url=f'https://careers.example.com/{i}') for i,name in enumerate(names)]
    data['offers'].append(dict(data['offers'][-1],title='Another desk',url='https://careers.example.com/same'))
    data['offers']+=[dict(base,title=f'Sales Programme ({lang} Speaker)',url=f'https://careers.example.com/{lang}') for lang in ('Thai','Japanese')]
    page.emulate_media(color_scheme=scheme)
    page.evaluate('load()')
    page.locator('.card-variants:not([hidden])').wait_for()
    bands=dict()
    for name,colour in page.locator('.card').evaluate_all("cards => cards.map(card => [card.querySelector('.company').textContent,getComputedStyle(card,'::before').backgroundColor])"):
        assert bands.setdefault(name,colour)==colour
    assert len({bands[name] for name in names})==len(names)
    card=page.locator('.card').first
    before=card.evaluate("node => getComputedStyle(node,'::before').backgroundColor")
    card.hover(); page.wait_for_timeout(350)
    assert card.evaluate("node => getComputedStyle(node,'::before').backgroundColor")!=before
    # The list of variants follows the theme.
    page.locator('.card-variants:not([hidden]) summary').click()
    assert (page.locator('.card-variants[open] ul').evaluate("node => getComputedStyle(node).backgroundColor")=='rgb(255, 255, 255)')==(scheme=='light')


@pytest.mark.parametrize('scheme',['light','dark'])
def test_contract_types_share_one_pill_colour(screen,scheme):
    page,data=screen
    base=data['offers'][0]
    data['offers']=[dict(base,kind=kind,title=title,url=f'https://careers.example.com/{title}')
                    for kind,title in (('Stage','A'),('VIE','B'),('Graduate','C'),('Graduate','Junior D'))]
    page.emulate_media(color_scheme=scheme)
    page.evaluate('load()')
    styles=page.locator('.card .kind').evaluate_all(
        'nodes => nodes.map(node => getComputedStyle(node).color+getComputedStyle(node).backgroundColor)')
    assert len(styles)==4 and len(set(styles))==1
