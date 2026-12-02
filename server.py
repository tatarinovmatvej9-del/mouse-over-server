# -*- coding: utf-8 -*-
"""MOUSE_OVER - сервер 3v3 (asyncio + websockets) и общее игровое ядро БЕЗ pygame.

Запуск сервера:   pip install websockets && python server.py
Порт берётся из переменной окружения PORT (Render, Bot-Hosting.net и т.п.), по умолчанию 8765.
Клиент (main.py) импортирует отсюда героев, симуляцию и snap() для офлайн-режима, поэтому
server.py должен лежать рядом с main.py (и попадать в APK).
"""
import asyncio, json, math, os, random, time

hyp, cos, sin, atan2, pi = math.hypot, math.cos, math.sin, math.atan2, math.pi
W, H = 1280, 720
TICK = 30                      # тикрейт сервера, Гц
SLOTS = ['m1', 'm2', 'shift', 'e', 'q']
SKIN_COUNT = 10
STS = ('inv', 'dr', 'grasp', 'stun', 'lift', 'rush', 'boosted', 'valk', 'visor', 'shred', 'sprint', 'breath', 'ga')


# ---------------- карта ----------------
class Box:
    __slots__ = ('left', 'top', 'right', 'bottom')
    def __init__(s, x, y, w, h): s.left, s.top, s.right, s.bottom = x, y, x + w, y + h
WALLS_T = [(570, 170, 140, 28), (570, 522, 140, 28), (360, 300, 36, 120), (884, 300, 36, 120),
           (250, 120, 60, 60), (970, 120, 60, 60), (250, 540, 60, 60), (970, 540, 60, 60)]
WALLS = [Box(*t) for t in WALLS_T]
POINT, PR = (640, 360), 95
def circ_rect(x, y, r, w):
    cx = max(w.left, min(x, w.right)); cy = max(w.top, min(y, w.bottom)); return (x - cx) ** 2 + (y - cy) ** 2 < r * r
def blocked(x, y, r): return any(circ_rect(x, y, r, w) for w in WALLS)
def spawn(team, i): return (70 + (i % 2) * 45, 240 + i * 120) if team == 0 else (W - 70 - (i % 2) * 45, 240 + i * 120)

# ---------------- герои (ребрендинг) ----------------
HEROES = {
 'bor': dict(name='Боров', role='Танк', hp=600, spd=190, r=22, rng=260,
   ab=[('m1', 'Костолом', 'Дробовик: 5 дробинок с разбросом.'), ('m2', 'Ржавая граната', 'Медленный снаряд, взрывается по площади.'),
       ('shift', 'Глоток самогона', 'Лечит 300 ед. за 2 сек и снижает урон на 50%.'), ('e', 'Рваный крюк', 'Притягивает врага и оглушает его.'),
       ('q', 'Шрапнельный шквал', '6 сек непрерывного огня шрапнелью.')],
   lore='Рейдер из выжженных пустошей, когда-то собиравший металлолом на брошенных заводах. Огромный, медлительный и почти неубиваемый - он затягивает врагов крюком прямо под ствол своего дробовика.'),
 'kva': dict(name='Квазар', role='Танк', hp=450, spd=200, r=20, rng=380,
   ab=[('m1', 'Гравитационная сфера', 'Отскакивающая сфера, взрывается при контакте.'), ('m2', 'Поглощающее поле', 'Захватывает снаряды спереди и превращает их в щит.'),
       ('shift', 'Обломок астероида', 'Бросает глыбу: урон и оглушение.'), ('e', 'Силовая линза', 'Ставит барьер в точке курсора (6 сек).'),
       ('q', 'Коллапс', 'Поднимает врагов вокруг и отнимает 45% их здоровья.')],
   lore='Астрофизик орбитальной обсерватории «Зенит». Опыт с гравитационным полем вышел из-под контроля, и теперь Квазар повелевает притяжением: поднимает врагов в воздух и ставит барьеры из искривлённого пространства.'),
 'hro': dict(name='Хроно', role='Урон', hp=150, spd=285, r=14, rng=230,
   ab=[('m1', 'Хроно-пистолеты', 'Очень быстрая стрельба.'), ('shift', 'Скачок', '3 заряда: рывок в направлении движения.'),
       ('e', 'Откат времени', 'Вернуться на позицию 3 секунды назад (вместе со здоровьем).'), ('q', 'Темпоральная мина', 'Липкая мина, огромный урон по области.')],
   lore='Тэя Ковальд - пилот-испытатель, чей экспериментальный истребитель выбросило из потока времени. Хроноякорь на груди удерживает её в настоящем, а скорость и дерзость делают её грозой любого боя.'),
 'vet': dict(name='Ветеран', role='Урон', hp=200, spd=230, r=15, rng=450,
   ab=[('m1', 'Импульсная винтовка', 'Точная автоматическая стрельба.'), ('m2', 'Ракетный залп', 'Ракета с уроном по области.'),
       ('shift', 'Рывок', '3 секунды ускоренного бега.'), ('e', 'Полевой медпункт', 'Зона лечения союзников на 5 сек.'),
       ('q', 'Боевой прицел', '6 сек автонаведения на ближайшего врага.')],
   lore='Бывший командир отряда «Серый рубеж», которого давно считали погибшим. Теперь он одиночка с импульсной винтовкой и боевым прицелом, не прощающий старых долгов.'),
 'ser': dict(name='Серафим', role='Поддержка', hp=200, spd=240, r=15, rng=380,
   ab=[('m1', 'Луч жизни', 'Держите на союзнике в прицеле; если союзников нет - стреляет из бластера.'), ('m2', 'Луч ярости', '+30% к урону союзника.'),
       ('shift', 'Крылатый рывок', 'Полёт к ближайшему союзнику в прицеле.'), ('e', 'Второе дыхание', 'Возвращает павшего союзника рядом.'),
       ('q', 'Сияние серафима', '12 сек: полёт, сильное лечение, длинные лучи.')],
   lore='Полевой медик ордена «Белое крыло». Она ненавидит насилие, но не оставит союзника умирать: крылья несут её к раненым, лучи исцеляют, а дыхание возвращает павших в строй.'),
 'kit': dict(name='Кицунэ', role='Поддержка', hp=225, spd=255, r=15, rng=400,
   ab=[('m1', 'Кунаи', 'Быстрые метательные ножи, бывают критические.'), ('m2', 'Целебные талисманы', '3 самонаводящихся талисмана лечат союзников.'),
       ('shift', 'Шаг лисы', 'Телепорт к союзнику в прицеле или рывок вперёд.'), ('e', 'Колокольчик-оберег', 'Союзники рядом на миг неуязвимы.'),
       ('q', 'Девять хвостов', '8 сек: союзники быстрее бегают и перезаряжают умения.')],
   lore='Аяме - юная жрица и синоби из горного храма. Она соединяет духовные обряды и ловкость ниндзя: талисманами лечит друзей, а лисьим шагом мгновенно оказывается рядом с ними.'),
}

# ---------------- юнит ----------------
class Unit:
    def __init__(s, hero, team, i, player=False):
        s.hero, s.team, s.i, s.player, s.d = hero, team, i, player, HEROES[hero]
        s.human = False; s.nick = ''; s.skin = 0; s.pts = 0.0       # human = управляется по сети
        s.maxhp, s.r, s.ult = s.d['hp'], s.d['r'], 30
        s.bias = random.uniform(-1, 1); s.off = (random.uniform(-60, 60), random.uniform(-60, 60))
        s.cdmax = {k: 1 for k in SLOTS}; s.reset()
    def reset(s):
        s.x, s.y = spawn(s.team, s.i); s.hp = s.maxhp; s.alive = True; s.respawn = 0
        s.cd = {k: 0 for k in SLOTS}; s.st = {}; s.shield = 0; s.aim = 0 if s.team == 0 else pi; s.aimd = 200
        s.btn = set(); s.press = set(); s.mv = [0, 0]; s.charges = 3; s.rech = 0; s.hist = []; s.ht = 0; s.beam = None; s.gat = None
    def has(s, k): return s.st.get(k, 0) > 0

# ---------------- способности ----------------
def dash(u, ang, dist):
    for _ in range(int(dist / 8)):
        nx, ny = u.x + cos(ang) * 8, u.y + sin(ang) * 8
        if blocked(nx, ny, u.r) or not (0 < nx < W and 50 < ny < H): break
        u.x, u.y = nx, ny
def a_bor(g, u, k):
    if k == 'm1':
        if u.has('shred'): g.shot(u, 'pel', 720, 7, .35, 3, .45); return .05
        for _ in range(5): g.shot(u, 'pel', 700, 9, .22, 3, .4)
        g.sfx('shoot'); return .6
    if k == 'm2': g.shot(u, 'flak', 520, 55, 0, 9, .9, rad=70); return 1.1
    if k == 'shift': u.st['breath'] = 2; u.st['dr'] = 2; return 8
    if k == 'e': g.shot(u, 'hook', 950, 25, 0, 7, .5); return 6
    if k == 'q': u.st['shred'] = 6; return 0
def a_kva(g, u, k):
    if k == 'm1': g.shot(u, 'sphere', 420, 45, 0, 8, 1.4, rad=60, bounce=2); return .9
    if k == 'm2': u.st['grasp'] = 1.8; return 9
    if k == 'shift': g.shot(u, 'rock', 650, 60, 0, 12, .8); return 8
    if k == 'e':
        d = min(260, u.aimd); g.barr.append(dict(x=u.x + cos(u.aim) * d, y=u.y + sin(u.aim) * d, r=60, hp=500, team=u.team, life=6)); return 10
    if k == 'q':
        n = 0
        for t in g.units:
            if t.alive and t.team != u.team and hyp(t.x - u.x, t.y - u.y) < 300:
                g.hurt(u, t, t.hp * .45); t.st['stun'] = 2; t.st['lift'] = 2; n += 1
        g.ring(u.x, u.y, 300, (200, 120, 255)); return 0 if n else None
def a_hro(g, u, k):
    if k == 'm1': g.shot(u, 'bul', 900, 4, .05, 3, .5); g.sfx('shoot'); return .05
    if k == 'shift':
        if u.charges <= 0: return None
        mv = u.mv; ang = atan2(mv[1], mv[0]) if mv[0] or mv[1] else u.aim
        g.ring(u.x, u.y, 25, (120, 220, 255)); dash(u, ang, 170); u.charges -= 1; return .15
    if k == 'e':
        if len(u.hist) < 5: return None
        x, y, hp = u.hist[0]; g.ring(u.x, u.y, 30, (120, 220, 255)); u.x, u.y, u.hp = x, y, max(u.hp, hp); u.st['inv'] = .4; return 12
    if k == 'q': g.shot(u, 'bomb', 520, 350, 0, 7, 1.5, rad=160, stuck=None); return 0
def a_vet(g, u, k):
    if k == 'm1': g.shot(u, 'bul', 1100, 7, .015 if u.has('visor') else .05, 3, .6); g.sfx('shoot'); return .06 if u.has('visor') else .08
    if k == 'm2': g.shot(u, 'rocket', 720, 90, 0, 6, 1, rad=70); return 7
    if k == 'shift': u.st['sprint'] = 3; return 6
    if k == 'e': g.zones.append(dict(x=u.x, y=u.y, r=110, life=5, team=u.team)); return 15
    if k == 'q': u.st['visor'] = 6; return 0
def a_ser(g, u, k):
    v = u.has('valk'); rng = 460 if v else 340
    if k in ('m1', 'm2'):
        t = g.cone(u, rng)
        if t is None:
            return None if k == 'm2' else (g.shot(u, 'bul', 900, 12, .02, 3, .6) or .13)
        if k == 'm1': g.heal(u, t, 55 * g.dt * (1.5 if v else 1)); u.beam = (t, (90, 255, 120))
        else: t.st['boosted'] = .3; u.beam = (t, (255, 170, 60))
        return 0
    if k == 'shift':
        t = g.cone(u, 700, .6)
        if t is None: return None
        u.gat = t; u.st['ga'] = 1.2; return 2
    if k == 'e':
        for t in g.units:
            if t.team == u.team and not t.alive and t.respawn > 0 and hyp(t.x - u.x, t.y - u.y) < 320:
                t.alive = True; t.hp = t.maxhp * .6; t.respawn = 0; u.pts += 150; g.ring(t.x, t.y, 50, (255, 240, 150)); return 25
        return None
    if k == 'q': u.st['valk'] = 12; return 0
def a_kit(g, u, k):
    if k == 'm1': g.shot(u, 'kunai', 1100, 44 if random.random() < .2 else 22, .01, 3, .6); g.sfx('shoot'); return .5
    if k == 'm2':
        for i in (-.12, 0, .12): g.shot(u, 'ofuda', 520, 30, 0, 5, 1.6, ang=u.aim + i)
        return 1
    if k == 'shift':
        t = g.cone(u, 900, .5)
        g.ring(u.x, u.y, 25, (255, 150, 150))
        if t: u.x, u.y = t.x - 30 * cos(u.aim), t.y - 30 * sin(u.aim)
        else: dash(u, u.aim, 170)
        return 6
    if k == 'e':
        for a in g.units:
            if a.alive and a.team == u.team and hyp(a.x - u.x, a.y - u.y) < 130: a.st['inv'] = .9
        g.ring(u.x, u.y, 130, (255, 255, 255)); return 14
    if k == 'q':
        for a in g.units:
            if a.alive and a.team == u.team: a.st['rush'] = 8
        return 0
ABIL = dict(bor=a_bor, kva=a_kva, hro=a_hro, vet=a_vet, ser=a_ser, kit=a_kit)

# ---------------- игра ----------------
class Game:
    def __init__(s, units, diff=1):
        s.units, s.diff = units, diff
        s.player = next((u for u in units if u.player), None)
        s.wins = [0, 0]; s.round = 1; s.done = False; s.winner = None; s.feed = []; s.t = 0; s.dt = 0
        s.nfx, s.snd = [], set(); s.new_round()
    def new_round(s):
        for u in s.units: u.reset()
        s.proj, s.barr, s.zones = [], [], []
        s.owner = None; s.cap = [0, 0]; s.score = [0, 0]; s.phase = 'count'; s.timer = 3.5; s.banner = ''
    def sfx(s, n): s.snd.add(n)
    def ring(s, x, y, r, col): s.nfx.append([x, y, r, col])
    def shot(s, u, kind, spd, dmg, spread=0, r=4, life=1, ang=None, **kw):
        a = (u.aim if ang is None else ang) + random.uniform(-spread, spread)
        s.proj.append(dict(x=u.x + cos(a) * (u.r + 4), y=u.y + sin(a) * (u.r + 4), vx=cos(a) * spd, vy=sin(a) * spd, team=u.team, src=u,
                           kind=kind, dmg=dmg, r=r, life=life, **kw))
    def cone(s, u, rng, cone=.35):
        best, bd = None, 1e9
        for a in s.units:
            if a is u or not a.alive or a.team != u.team: continue
            d = hyp(a.x - u.x, a.y - u.y)
            if d > rng: continue
            da = abs((atan2(a.y - u.y, a.x - u.x) - u.aim + pi) % (2 * pi) - pi)
            if (da < cone or d < 50) and d < bd: best, bd = a, d
        return best
    def hurt(s, src, t, amt):
        if not t.alive or t.has('inv'): return
        if src and src.has('boosted'): amt *= 1.3
        if t.has('dr'): amt *= .5
        if t.shield > 0: a = min(t.shield, amt); t.shield -= a; amt -= a
        dealt = max(0, min(amt, t.hp)); t.hp -= amt; s.sfx('hit')
        if src and src.team != t.team: src.pts += dealt * .35            # очки для «лучшего момента»
        if src and not (src.has('shred') or src.has('visor') or src.has('valk')): src.ult = min(100, src.ult + amt * .04)
        if t.hp <= 0:
            t.alive = False; t.respawn = 5; t.beam = None
            if src: src.pts += 120; s.feed.append([f"{src.d['name']} убил {t.d['name']}", 4, src.team])
    def heal(s, src, t, amt):
        if t.alive and t.hp < t.maxhp:
            a = min(amt, t.maxhp - t.hp); t.hp += a; src.pts += a * .6; src.ult = min(100, src.ult + a * .05); s.sfx('heal')
    def boom(s, x, y, rad, dmg, team, src, stun=0):
        s.ring(x, y, rad, (255, 180, 60)); s.sfx('boom')
        for t in s.units:
            if t.alive and t.team != team:
                d = hyp(t.x - x, t.y - y)
                if d < rad + t.r:
                    s.hurt(src, t, dmg * max(.4, min(1, 1 - (d - rad * .5) / (rad * .5 + t.r))))
                    if stun: t.st['stun'] = stun
    def use(s, u, slot):
        if u.cd[slot] > 0 or u.has('stun') or (slot == 'q' and u.ult < 100): return
        c = ABIL[u.hero](s, u, slot)
        if c is not None:
            u.cd[slot] = c; u.cdmax[slot] = max(c, .1)
            if slot == 'q': u.ult = 0; s.sfx('ult'); s.ring(u.x, u.y, 60, (255, 255, 120))
            elif slot in ('shift', 'e'): s.sfx('abil')
    def player_input(s, u): pass         # локальный игрок (офлайн): ввод выставляет клиент
    # ---- боты ----
    def think(s, u):
        d = u.d; foes = [t for t in s.units if t.alive and t.team != u.team]
        mates = [t for t in s.units if t.alive and t.team == u.team and t is not u]
        near = min(foes, key=lambda t: hyp(t.x - u.x, t.y - u.y)) if foes else None
        nd = hyp(near.x - u.x, near.y - u.y) if near else 9999
        u.btn = set(); jit = [.16, .08, .03][s.diff]; rng = d['rng']; sup = d['role'] == 'Поддержка'
        tx, ty = POINT[0] + u.off[0], POINT[1] + u.off[1]
        if sup and mates:
            m = min(mates, key=lambda a: a.hp / a.maxhp + hyp(a.x - u.x, a.y - u.y) / 1500); tx, ty = m.x + 40, m.y + 40
        if u.hp < u.maxhp * .3 and not sup: tx, ty = spawn(u.team, u.i)
        dx, dy = tx - u.x, ty - u.y; dist = hyp(dx, dy)
        mv = [dx / dist, dy / dist] if dist > 40 else [0, 0]
        if near and nd < rng * .7 and not sup:
            a = atan2(near.y - u.y, near.x - u.x); st = sin(s.t * 1.5 + u.bias * 5) * .8; mv = [-sin(a) * st, cos(a) * st]
        if blocked(u.x + mv[0] * 35, u.y + mv[1] * 35, u.r): mv = [-mv[1] * (1 if u.bias > 0 else -1), mv[0] * (1 if u.bias > 0 else -1)]
        u.mv = mv
        ht = None
        if u.hero in ('ser', 'kit'):
            hurt = [a for a in mates if a.hp < a.maxhp * .9 and hyp(a.x - u.x, a.y - u.y) < (330 if u.hero == 'ser' else 520)]
            if hurt: ht = min(hurt, key=lambda a: a.hp / a.maxhp)
        if ht:
            u.aim = atan2(ht.y - u.y, ht.x - u.x); u.btn.add('m1' if u.hero == 'ser' else 'm2')
        elif u.hero == 'ser' and mates and hyp(mates[0].x - u.x, mates[0].y - u.y) < 320 and not (near and nd < 300):
            m = min(mates, key=lambda a: hyp(a.x - u.x, a.y - u.y)); u.aim = atan2(m.y - u.y, m.x - u.x); u.btn.add('m2')
        elif near and nd < rng * 1.4:
            u.aim = atan2(near.y - u.y, near.x - u.x) + random.gauss(0, jit); u.btn.add('m1'); u.aimd = nd * .5
        r = random.random; h = u.hero; hpf = u.hp / u.maxhp
        if near and nd < rng * 1.2:
            if h == 'bor':
                if hpf < .6: u.press.add('shift')
                if r() < .02: u.press.add('e')
                if r() < .03: u.btn.add('m2')
            elif h == 'kva':
                if r() < .02: u.btn.add('m2')
                if r() < .015: u.press.add('shift')
                if r() < .01: u.press.add('e')
            elif h == 'hro':
                if r() < .03: u.press.add('shift')
                if hpf < .35: u.press.add('e')
            elif h == 'vet':
                if r() < .015: u.btn.add('m2')
                if r() < .01 or hpf < .7: u.press.add('e' if hpf < .7 else 'shift')
            elif h == 'kit':
                if hpf < .5 or ht: u.press.add('e')
            if u.ult >= 100 and nd < (280 if h == 'kva' else rng * 1.2) and r() < .02: u.press.add('q')
        if h == 'ser':
            if ht and hyp(ht.x - u.x, ht.y - u.y) > 200 and r() < .05: u.press.add('shift')
            if any(not t.alive and t.team == u.team and t.respawn > 0 for t in s.units) and r() < .05: u.press.add('e')
            if u.ult >= 100 and ht and r() < .02: u.press.add('q')
        if h == 'kit' and u.ult >= 100 and near and nd < 500 and r() < .02: u.press.add('q')
    # ---- обновление ----
    def update_unit(s, u, dt):
        if not u.alive:
            u.respawn -= dt
            if u.respawn <= 0: u.reset()
            return
        for k in SLOTS: u.cd[k] = max(0, u.cd[k] - dt * (2 if u.has('rush') else 1))
        for k in list(u.st):
            u.st[k] -= dt
            if u.st[k] <= 0: del u.st[k]
        if not (u.has('shred') or u.has('visor') or u.has('valk') or u.has('rush')): u.ult = min(100, u.ult + dt * 1.2)
        if u.charges < 3:
            u.rech += dt
            if u.rech >= 3: u.charges += 1; u.rech = 0
        u.ht += dt
        if u.ht > .1:
            u.ht = 0; u.hist.append((u.x, u.y, u.hp))
            if len(u.hist) > 30: u.hist.pop(0)
        if u.has('breath'): u.hp = min(u.maxhp, u.hp + 150 * dt)
        if u.has('visor') and 'm1' in u.btn:
            foes = [t for t in s.units if t.alive and t.team != u.team and hyp(t.x - u.x, t.y - u.y) < 650]
            if foes: t = min(foes, key=lambda t: hyp(t.x - u.x, t.y - u.y)); u.aim = atan2(t.y - u.y, t.x - u.x)
        u.beam = None
        if not u.has('stun'):
            for k in u.press: s.use(u, k)
            for k in ('m1', 'm2'):
                if k in u.btn: s.use(u, k)
        u.press.clear()
        sp = u.d['spd'] * (1.6 if u.has('sprint') else 1) * (1.3 if u.has('rush') else 1) * (1.35 if u.has('valk') else 1) * (.6 if u.has('shred') else 1)
        if u.has('stun'): sp = 0
        mx, my = u.mv; n = hyp(mx, my)
        if n > 1: mx, my = mx / n, my / n
        u.x += mx * sp * dt; u.y += my * sp * dt
        if u.has('ga') and u.gat and u.gat.alive:
            a = atan2(u.gat.y - u.y, u.gat.x - u.x)
            if hyp(u.gat.x - u.x, u.gat.y - u.y) > 40: u.x += cos(a) * 800 * dt; u.y += sin(a) * 800 * dt
            else: u.st.pop('ga', None)
        if not (u.has('valk') or u.has('ga')):
            for w in WALLS:
                cx = max(w.left, min(u.x, w.right)); cy = max(w.top, min(u.y, w.bottom)); dx, dy = u.x - cx, u.y - cy; dd = hyp(dx, dy)
                if dd < u.r:
                    if dd == 0: u.y = w.top - u.r
                    else: u.x, u.y = cx + dx / dd * u.r, cy + dy / dd * u.r
        u.x = max(u.r, min(W - u.r, u.x)); u.y = max(50 + u.r, min(H - u.r, u.y))
        u.x = min(u.x, W - 170) if u.team == 0 else max(u.x, 170)
    def upd_proj(s, dt):
        for p in s.proj[:]:
            k = p['kind']; dead = False
            if k == 'ofuda':
                c = [a for a in s.units if a.alive and a.team == p['team'] and a is not p['src'] and hyp(a.x - p['x'], a.y - p['y']) < 700]
                if c:
                    a = min(c, key=lambda a: a.hp / a.maxhp); sp = hyp(p['vx'], p['vy']); cur = atan2(p['vy'], p['vx'])
                    diff = (atan2(a.y - p['y'], a.x - p['x']) - cur + pi) % (2 * pi) - pi; cur += max(-6 * dt, min(6 * dt, diff))
                    p['vx'], p['vy'] = cos(cur) * sp, sin(cur) * sp
            stuck = k == 'bomb' and p['stuck'] is not None
            if stuck:
                if p['stuck'] != 'g': p['x'], p['y'] = p['stuck'].x, p['stuck'].y
            else:
                p['x'] += p['vx'] * dt; p['y'] += p['vy'] * dt
            p['life'] -= dt
            if not stuck:
                if any(circ_rect(p['x'], p['y'], p['r'], w) for w in WALLS):
                    if k == 'sphere' and p['bounce'] > 0:
                        p['x'] -= p['vx'] * dt; p['y'] -= p['vy'] * dt
                        if any(circ_rect(p['x'] + p['vx'] * dt, p['y'], p['r'], w) for w in WALLS): p['vx'] = -p['vx']
                        else: p['vy'] = -p['vy']
                        p['bounce'] -= 1
                    elif k == 'bomb': p['stuck'] = 'g'; p['life'] = 1.1
                    else: dead = True
                if not (0 < p['x'] < W and 0 < p['y'] < H): dead = True
                if not dead and k != 'ofuda':
                    for b in s.barr:
                        if b['team'] != p['team'] and hyp(b['x'] - p['x'], b['y'] - p['y']) < b['r'] + p['r']:
                            b['hp'] -= p['dmg']; dead = True
                            if k in ('rocket', 'flak', 'sphere', 'bomb'): s.boom(p['x'], p['y'], p['rad'], 0, p['team'], p['src'])
                            break
                if not dead and k not in ('ofuda',):
                    for t in s.units:
                        if t.alive and t.team != p['team'] and t.has('grasp') and hyp(t.x - p['x'], t.y - p['y']) < t.r + 34:
                            if abs((atan2(p['y'] - t.y, p['x'] - t.x) - t.aim + pi) % (2 * pi) - pi) < 1.1:
                                t.shield = min(200, t.shield + p['dmg'] * .5); dead = True; break
                if not dead:
                    for t in s.units:
                        if not t.alive or hyp(t.x - p['x'], t.y - p['y']) >= t.r + p['r']: continue
                        if k == 'ofuda':
                            if t.team == p['team'] and t is not p['src']: s.heal(p['src'], t, p['dmg']); dead = True; break
                        elif t.team != p['team']:
                            if k in ('bul', 'pel', 'kunai'): s.hurt(p['src'], t, p['dmg']); dead = True
                            elif k in ('flak', 'rocket', 'sphere'): s.boom(p['x'], p['y'], p['rad'], p['dmg'], p['team'], p['src']); dead = True
                            elif k == 'rock': s.hurt(p['src'], t, p['dmg']); t.st['stun'] = .8; dead = True
                            elif k == 'hook':
                                s.hurt(p['src'], t, p['dmg']); a = atan2(t.y - p['src'].y, t.x - p['src'].x); sr = p['src']
                                t.x, t.y = sr.x + cos(a) * (sr.r + t.r + 8), sr.y + sin(a) * (sr.r + t.r + 8); t.st['stun'] = .8; dead = True
                            elif k == 'bomb': p['stuck'] = t; p['life'] = 1.1
                            break
            if p['life'] <= 0 and not dead:
                dead = True
                if k in ('flak', 'rocket', 'sphere'): s.boom(p['x'], p['y'], p['rad'], p['dmg'], p['team'], p['src'])
                if k == 'bomb': s.boom(p['x'], p['y'], p['rad'], p['dmg'], p['team'], p['src'])
            if dead and p in s.proj: s.proj.remove(p)
    def upd_point(s, dt):
        n = [sum(1 for u in s.units if u.alive and u.team == t and hyp(u.x - POINT[0], u.y - POINT[1]) < PR) for t in (0, 1)]
        if n[0] and n[1]: s.banner = 'ОСПАРИВАЕТСЯ'; return
        s.banner = ''
        if not (n[0] or n[1]): return
        t = 0 if n[0] else 1
        if s.owner is None or s.owner != t:
            s.cap[t] += dt / (5 if s.owner is None else 6)
            if s.cap[t] >= 1: s.owner = t; s.cap = [0, 0]
        else:
            s.cap = [0, 0]; s.score[t] += dt * 2.2
            if s.score[t] >= 100:
                s.wins[t] += 1; s.phase = 'end'; s.timer = 3.5; s.score[t] = 100; s.sfx('win')
                if s.wins[t] >= 2: s.winner = t
    def update(s, dt):
        s.dt = dt; s.t += dt
        s.feed = [f for f in s.feed if (f.__setitem__(1, f[1] - dt) or f[1] > 0)]
        if s.phase != 'play':
            for u in s.units: u.press.clear()
            s.timer -= dt
            if s.timer <= 0:
                if s.phase == 'count': s.phase = 'play'
                elif s.winner is not None: s.done = True
                else: s.round += 1; s.new_round()
            return
        for u in s.units:
            if u.alive:
                if u.player: s.player_input(u)
                elif not u.human: s.think(u)
            s.update_unit(u, dt)
        s.upd_proj(dt)
        for b in s.barr[:]:
            b['life'] -= dt
            if b['life'] <= 0 or b['hp'] <= 0: s.barr.remove(b)
        for z in s.zones[:]:
            z['life'] -= dt
            if z['life'] <= 0: s.zones.remove(z)
            else:
                for a in s.units:
                    if a.alive and a.team == z['team'] and hyp(a.x - z['x'], a.y - z['y']) < z['r']: a.hp = min(a.maxhp, a.hp + 35 * dt)
        s.upd_point(dt)

# ---------------- сжатый снимок мира ----------------
def snap(g):
    """Компактный снимок состояния (координаты округлены до 0.1). Используется и сервером, и офлайн-клиентом."""
    r1 = lambda v: round(v, 1)
    us = []
    for u in g.units:
        d = {'h': u.hero, 'k': u.skin, 't': u.team, 'x': r1(u.x), 'y': r1(u.y), 'a': round(u.aim, 2), 'hp': round(u.hp), 'al': 1 if u.alive else 0,
             'rs': r1(max(0, u.respawn)), 'sh': round(u.shield), 'ul': round(u.ult), 'pt': round(u.pts), 'n': u.nick, 'ch': u.charges,
             'cd': [r1(u.cd[k]) for k in SLOTS], 'cm': [r1(u.cdmax[k]) for k in SLOTS], 'st': [k for k in STS if u.has(k)]}
        if u.beam and u.beam[0].alive: d['bm'] = [r1(u.beam[0].x), r1(u.beam[0].y), list(u.beam[1])]
        us.append(d)
    pr = [[p['kind'], r1(p['x']), r1(p['y']), p['r'], 0 if p.get('stuck') is not None else round(p['vx']), 0 if p.get('stuck') is not None else round(p['vy'])] for p in g.proj]
    fx = [[r1(f[0]), r1(f[1]), round(f[2]), list(f[3])] for f in g.nfx]; sn = sorted(g.snd); g.nfx, g.snd = [], set()
    return {'t': 's', 'ph': g.phase, 'tm': r1(max(0, g.timer)), 'rd': g.round, 'wn': g.wins, 'sc': [r1(x) for x in g.score], 'cp': [round(x, 2) for x in g.cap],
            'ow': g.owner, 'bn': g.banner, 'wi': g.winner, 'dn': 1 if g.done else 0, 'u': us, 'p': pr,
            'b': [[r1(b['x']), r1(b['y']), b['r'], round(b['hp']), b['team']] for b in g.barr], 'z': [[r1(z['x']), r1(z['y']), z['r'], z['team']] for z in g.zones],
            'f': fx, 'fd': [[f[0], r1(f[1]), f[2]] for f in g.feed[-4:]], 'sn': sn}

# ====================== СЕТЕВАЯ ЧАСТЬ ======================
def num(v, lo, hi, default=0.0):
    try: v = float(v)
    except (TypeError, ValueError): return default
    return max(lo, min(hi, v)) if math.isfinite(v) else default

class Room:
    """Один матч 3v3: до 6 живых игроков, пустые слоты занимают боты."""
    def __init__(s):
        s.conns = {}                     # индекс юнита -> websocket
        s.game = Game(s.fresh_units(None), 1); s.over = 0.0
    @staticmethod
    def bot(team, i, taken):
        pool = [h for h in HEROES if h not in taken] or list(HEROES)
        u = Unit(random.choice(pool), team, i); u.skin = random.randrange(SKIN_COUNT); return u
    def fresh_units(s, old):
        units = []
        for team in (0, 1):
            taken = [o.hero for o in (old[team * 3:team * 3 + 3] if old else []) if o.human]
            for i in range(3):
                o = old[team * 3 + i] if old else None
                if o is not None and o.human:
                    u = Unit(o.hero, team, i); u.human, u.nick, u.skin = True, o.nick, o.skin
                else:
                    u = s.bot(team, i, taken); taken.append(u.hero)
                units.append(u)
        return units
    def humans(s, team): return sum(1 for i in range(3) if s.game.units[team * 3 + i].human)
    def join(s, ws, hero, skin, nick):
        h0, h1 = s.humans(0), s.humans(1)          # новый игрок заменяет бота в команде, где людей меньше
        team = 0 if h0 < h1 else 1 if h1 < h0 else random.choice((0, 1))
        i = next(i for i in range(3) if not s.game.units[team * 3 + i].human)
        u = Unit(hero, team, i); u.human, u.nick, u.skin = True, nick, skin
        s.game.units[team * 3 + i] = u; s.conns[team * 3 + i] = ws; return team * 3 + i
    def leave(s, idx, ws):
        if s.conns.get(idx) is not ws: return
        del s.conns[idx]; team, i = divmod(idx, 3)       # на освободившееся место снова встаёт бот
        s.game.units[idx] = s.bot(team, i, [u.hero for u in s.game.units[team * 3:team * 3 + 3]])
    def apply_input(s, idx, ws, m):
        u = s.game.units[idx]
        if not u.human or s.conns.get(idx) is not ws: return
        mv = m.get('mv') if isinstance(m.get('mv'), list) and len(m['mv']) == 2 else (0, 0)
        u.mv = [num(mv[0], -1, 1), num(mv[1], -1, 1)]
        u.aim = num(m.get('aim'), -10, 10, u.aim); u.aimd = num(m.get('aimd'), 0, 2000, 200)
        b = m.get('btn'); u.btn = {k for k in b if k in ('m1', 'm2')} if isinstance(b, list) else set()
        p = m.get('press')
        if isinstance(p, list): u.press |= {k for k in p if k in ('shift', 'e', 'q')}
    async def run(s, lobby, bcast):
        dt = 1 / TICK; nxt = time.monotonic()
        try:
            while s.conns:
                g = s.game; g.update(dt)
                if g.done:
                    s.over += dt
                    if s.over > 4: s.game = Game(s.fresh_units(g.units), 1); s.over = 0.0     # новый матч для оставшихся
                data = json.dumps(snap(g), separators=(',', ':'), ensure_ascii=False)
                targets = list(s.conns.values())
                if bcast: bcast(targets, data)
                else: await asyncio.gather(*(w.send(data) for w in targets), return_exceptions=True)
                nxt += dt; d = nxt - time.monotonic()
                if d > 0: await asyncio.sleep(d)
                else: nxt = time.monotonic(); await asyncio.sleep(0)
        finally:
            if s in lobby.rooms: lobby.rooms.remove(s)

class Lobby:
    MAX_ROOMS = 40
    def __init__(s, bcast): s.rooms = []; s.bcast = bcast
    def join(s, ws, hero, skin, nick):
        room = next((r for r in s.rooms if len(r.conns) < 6), None)
        if room is None:
            if len(s.rooms) >= s.MAX_ROOMS: return None, None
            room = Room(); s.rooms.append(room)
            idx = room.join(ws, hero, skin, nick); asyncio.ensure_future(room.run(s, s.bcast)); return room, idx
        return room, room.join(ws, hero, skin, nick)

async def run_server():
    import websockets
    from http import HTTPStatus
    lobby = Lobby(getattr(websockets, 'broadcast', None))
    async def handler(ws, path=None):
        room = idx = None
        try:
            m = json.loads(await asyncio.wait_for(ws.recv(), 10))
            if m.get('t') != 'join': return
            hero = m.get('hero') if m.get('hero') in HEROES else random.choice(list(HEROES))
            skin = int(num(m.get('skin'), 0, SKIN_COUNT - 1)); nick = str(m.get('nick', ''))[:12]
            room, idx = lobby.join(ws, hero, skin, nick)
            if room is None: await ws.close(1013, 'server full'); return
            await ws.send(json.dumps({'t': 'welcome', 'id': idx, 'team': idx // 3}))
            async for raw in ws:
                try: m = json.loads(raw)
                except ValueError: continue
                if isinstance(m, dict) and m.get('t') == 'in': room.apply_input(idx, ws, m)
        except Exception:
            pass
        finally:
            if room is not None: room.leave(idx, ws)
    async def health(*a):        # отвечает 200 на обычные HTTP-запросы (health-check Render), поддерживает новый и старый API websockets
        if len(a) == 2 and hasattr(a[0], 'respond'):
            if a[1].headers.get('Upgrade', '').lower() != 'websocket': return a[0].respond(HTTPStatus.OK, 'MOUSE_OVER server OK\n')
        elif len(a) == 2 and a[1].get('Upgrade', '').lower() != 'websocket': return (HTTPStatus.OK, [], b'MOUSE_OVER server OK\n')
    port = int(os.environ.get("SERVER_PORT") or os.environ.get("PORT") or 25770)

    async with websockets.serve(handler, "0.0.0.0", port, process_request=health, max_size=8192, ping_interval=20, ping_timeout=30):
        print(f"MOUSE_OVER server: 0.0.0.0:{port}, tick {TICK} Hz", flush=True)
        await asyncio.Future()

if __name__ == '__main__':
    try: asyncio.run(run_server())
    except KeyboardInterrupt: pass
