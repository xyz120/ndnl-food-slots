import os, sqlite3, random, time, asyncio
import discord
from discord import app_commands
from discord.ext import commands

TOKEN = os.getenv('DISCORD_TOKEN') or os.getenv('BOT_TOKEN') or os.getenv('TOKEN')
GUILD = os.getenv('DISCORD_GUILD_ID')
db = sqlite3.connect(os.getenv('DB_PATH', 'casino.sqlite3'))
db.execute('CREATE TABLE IF NOT EXISTS players (guild INTEGER, user INTEGER, balance INTEGER DEFAULT 1000, daily INTEGER DEFAULT 0, spins INTEGER DEFAULT 0, jackpots INTEGER DEFAULT 0, reward TEXT DEFAULT "", PRIMARY KEY(guild,user))')
db.commit()
SYMBOLS = ['🍔','🍟','🥤','🍦','🍗','🍒']
lock = asyncio.Lock()
ADMIN_ROLE_NAME = "адмэнчик"

def is_casino_admin(member):
    return isinstance(member, discord.Member) and any(
        role.name.casefold() == ADMIN_ROLE_NAME.casefold() for role in member.roles
    )

def account(g,u):
    db.execute('INSERT OR IGNORE INTO players(guild,user) VALUES (?,?)',(g,u))
    db.commit()
    return db.execute('SELECT balance,daily,spins,jackpots,reward FROM players WHERE guild=? AND user=?',(g,u)).fetchone()

def embed(title,description):
    e=discord.Embed(title=title,description=description,color=0x216438)
    e.set_footer(text='Вкусно — и слот • Только виртуальные картошки')
    return e

class Bot(commands.Bot):
    async def setup_hook(self):
        if GUILD:
            guild=discord.Object(id=int(GUILD)); self.tree.copy_global_to(guild=guild); await self.tree.sync(guild=guild)
        else: await self.tree.sync()
        self.add_view(Menu())

bot=Bot(command_prefix='!',intents=discord.Intents.default(),allowed_mentions=discord.AllowedMentions.none())

async def spin(i):
    if not i.guild_id: return await i.response.send_message('Только на сервере Discord.',ephemeral=True)
    await i.response.defer(ephemeral=True)
    g,u=i.guild_id,i.user.id
    async with lock:
        b,*_=account(g,u)
        if b<50: return await i.followup.send('Недостаточно 🍟. Получи бесплатный /daily.',ephemeral=True)
        s=random.choices(SYMBOLS,k=3); n=len(set(s)); win=500 if n==1 else 100 if n==2 else 0
        db.execute('UPDATE players SET balance=balance+?, spins=spins+1,jackpots=jackpots+? WHERE guild=? AND user=?',(win-50,int(n==1),g,u)); db.commit()
        balance=b+win-50
    m=await i.followup.send(embed=embed('🎰 БИГ ДЖЕКПОТ','⬜ | ⬜ | ⬜'),ephemeral=True,wait=True)
    for k in range(1,4):
        await asyncio.sleep(.4)
        await m.edit(embed=embed('🎰 БИГ ДЖЕКПОТ',' | '.join(s[:k]+['⬜']*(3-k))))
    await m.edit(embed=embed('🎰 БИГ ДЖЕКПОТ',' | '.join(s)+f'\n\n'+('🎉 Джекпот!' if n==1 else 'Комбо!' if n==2 else 'Без выигрыша')+f'\nВыплата: {win} 🍟 • Стоимость: 50 🍟\nБаланс: **{balance} 🍟**'))

async def balance(i):
    b,*_=account(i.guild_id,i.user.id); await i.response.send_message(embed=embed('🍟 Баланс',f'У тебя **{b} 🍟**'),ephemeral=True)

async def daily(i):
    async with lock:
        b,d,*_=account(i.guild_id,i.user.id); now=int(time.time()); remaining=86400-(now-d)
        if remaining>0: msg=f'Следующий бонус <t:{d+86400}:R>.'
        else:
            db.execute('UPDATE players SET balance=balance+300,daily=? WHERE guild=? AND user=?',(now,i.guild_id,i.user.id)); db.commit(); msg=f'Получено 300 🍟! Баланс: {b+300} 🍟.'
    await i.response.send_message(embed=embed('🎁 Бесплатный бонус',msg),ephemeral=True)

class RouletteChoiceView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=90)

    @discord.ui.button(label='🍔 Чизбургер', style=discord.ButtonStyle.primary)
    async def cheese(self, i, button):
        await i.response.send_message('Для ставки используй `/roulette` и выбери «Чизбургер».', ephemeral=True)

    @discord.ui.button(label='🍗 Чикенбургер', style=discord.ButtonStyle.primary)
    async def chicken(self, i, button):
        await i.response.send_message('Для ставки используй `/roulette` и выбери «Чикенбургер».', ephemeral=True)

    @discord.ui.button(label='💥 Бигхит', style=discord.ButtonStyle.danger)
    async def bighit(self, i, button):
        await i.response.send_message('Для ставки используй `/roulette` и выбери «Бигхит».', ephemeral=True)


class Menu(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label='🎰 Слоты', style=discord.ButtonStyle.success, custom_id='food:spin', row=0)
    async def roll(self, i, button):
        await spin(i)

    @discord.ui.button(label='🃏 Двадцать одно', style=discord.ButtonStyle.primary, custom_id='food:blackjack', row=0)
    async def blackjack_button(self, i, button):
        await start_blackjack(i, 50)

    @discord.ui.button(label='🎡 Рулетка', style=discord.ButtonStyle.primary, custom_id='food:roulette', row=0)
    async def roulette_button(self, i, button):
        await i.response.send_message(
            embed=embed('🎡 БУРГЕРНАЯ РУЛЕТКА', 'Выбери сектор, затем сделай ставку командой `/roulette`.'),
            view=RouletteChoiceView(), ephemeral=True
        )

    @discord.ui.button(label='👤 Профиль', style=discord.ButtonStyle.secondary, custom_id='food:profile', row=1)
    async def profile_button(self, i, button):
        b,d,s,j,r=account(i.guild_id,i.user.id)
        await i.response.send_message(
            embed=embed('👤 ТВОЙ ПРОФИЛЬ',
                f'Баланс: **{b} 🍟**\nВращений: **{s}**\nДжекпотов: **{j}**\n'
                f'Титул: **{r or "Новичок"}**\n\nЕжедневный бонус: `/daily`'),
            ephemeral=True
        )

    @discord.ui.button(label='🍟 Баланс', style=discord.ButtonStyle.secondary, custom_id='food:balance', row=1)
    async def balance_button(self, i, button):
        await balance(i)

    @discord.ui.button(label='🏆 Топ', style=discord.ButtonStyle.secondary, custom_id='food:top', row=1)
    async def top_button(self, i, button):
        await send_top(i)


@bot.tree.command(name='casino',description='Открыть главное меню казино')
@app_commands.guild_only()
async def casino(i:discord.Interaction):
    description = (
        'Выбирай игру или открой свой профиль.\\n\\n'
        '🎰 **Слоты** — ставка 50 🍟\\n'
        '🃏 **Двадцать одно** — продукты вместо карт\\n'
        '🎡 **Рулетка** — чизбургер, чикенбургер или Бигхит\\n'
        '👤 **Профиль** — статистика и баланс\\n'
        '🏆 **Топ** — рейтинг игроков\\n\\n'
        'Начальный баланс: **1000 🍟**'
    )
    await i.response.send_message(embed=embed('🍔 ВКУСНО — И СЛОТ',description),view=Menu(),ephemeral=True)



# --- БУРГЕРНАЯ РУЛЕТКА ---
@bot.tree.command(name='roulette',description='Ставка на чизбургер, чикенбургер или Бигхит')
@app_commands.guild_only()
@app_commands.describe(choice='Выбери сектор', bet='Ставка в виртуальных картошках')
@app_commands.choices(choice=[
    app_commands.Choice(name='🍔 Чизбургер',value='cheese'),
    app_commands.Choice(name='🍗 Чикенбургер',value='chicken'),
    app_commands.Choice(name='💥 Бигхит',value='bighit')
])
async def roulette(i:discord.Interaction, choice:app_commands.Choice[str], bet:app_commands.Range[int,50,10000]):
    g,u=i.guild_id,i.user.id
    async with lock:
        b,*_=account(g,u)
        if bet>b:
            return await i.response.send_message(f'Не хватает картошек. Баланс: {b} 🍟',ephemeral=True)
        outcome=random.choices(['cheese','chicken','bighit'],weights=[18,18,1],k=1)[0]
        names={'cheese':'🍔 ЧИЗБУРГЕР','chicken':'🍗 ЧИКЕНБУРГЕР','bighit':'💥 БИГХИТ'}
        won=choice.value==outcome
        gross=bet*(36 if outcome=='bighit' else 2) if won else 0
        net=gross-bet if won else -bet
        db.execute('UPDATE players SET balance=balance+? WHERE guild=? AND user=?',(net,g,u))
        db.commit()
        new_balance=b+net
    result=f'🎉 Победа! Выплата: **{gross} 🍟** (включая ставку).' if won else 'Не повезло — ставка проиграна.'
    await i.response.send_message(embed=embed('🎡 БУРГЕРНАЯ РУЛЕТКА',
        f'Ставка: **{bet} 🍟** на {choice.name}\\nВыпал сектор: **{names[outcome]}**\\n'
        f'{result}\\nИзменение: **{net:+} 🍟**\\nБаланс: **{new_balance} 🍟**'),
        ephemeral=True)


# --- ДВАДЦАТЬ ОДНО: КОЛОДА ИЗ ПРОДУКТОВ ---
# Четыре "масти" — категории меню; достоинства изображаются продуктами.
FOOD_RANKS = {
    1: ('Туз', '🍔', 11),
    2: ('2', '🍟', 2),
    3: ('3', '🥤', 3),
    4: ('4', '🍦', 4),
    5: ('5', '🍗', 5),
    6: ('6', '🍎', 6),
    7: ('7', '🍩', 7),
    8: ('8', '🥪', 8),
    9: ('9', '🍕', 9),
    10: ('10', '🌭', 10),
    11: ('Валет', '🍫', 10),
    12: ('Дама', '🍰', 10),
    13: ('Король', '🍔✨', 10),
}
FOOD_SUITS = ['🍔', '🍟', '🥤', '🍦']

def draw_food_card():
    return (random.randint(1,13), random.randrange(4))

def food_card_text(card):
    rank,suit=card
    title,food,_=FOOD_RANKS[rank]
    return f'{food}{FOOD_SUITS[suit]}'

def food_hand_value(hand):
    total=sum(FOOD_RANKS[r][2] for r,_ in hand)
    aces=sum(1 for r,_ in hand if r==1)
    while total>21 and aces:
        total-=10
        aces-=1
    return total

def food_hand_text(hand):
    return '  '.join(food_card_text(card) for card in hand)

class BlackjackView(discord.ui.View):
    def __init__(self,guild_id,user_id,bet,hand,dealer):
        super().__init__(timeout=180)
        self.guild_id,self.user_id,self.bet=guild_id,user_id,bet
        self.hand,self.dealer=hand,dealer
        self.finished=False

    def make_embed(self,reveal_dealer=False,note=''):
        dealer_cards=food_hand_text(self.dealer) if reveal_dealer else food_card_text(self.dealer[0])+'  ❔'
        desc=(f'**Твои продукты:** {food_hand_text(self.hand)} '
              f'(**{food_hand_value(self.hand)} очков**)\\n'
              f'**Поднос дилера:** {dealer_cards}')
        if note:
            desc+='\\n\\n'+note
        return embed('🃏 ДВАДЦАТЬ ОДНО — МЕНЮ',desc)

    async def settle(self,interaction):
        if self.finished:
            return
        self.finished=True
        dealer_target=random.randint(17,21)
        while food_hand_value(self.dealer)<dealer_target:
            self.dealer.append(draw_food_card())
        player_total=food_hand_value(self.hand)
        dealer_total=food_hand_value(self.dealer)
        natural=len(self.hand)==2 and player_total==21
        if player_total>21:
            net,label=-self.bet,'Перебор! Ставка проиграна.'
        elif dealer_total>21 or player_total>dealer_total:
            gross=int(self.bet*2.5) if natural else self.bet*2
            net,label=gross-self.bet,('Натуральное 21! Выплата 2,5×.' if natural else 'Победа! Выплата 2×.')
        elif player_total==dealer_total:
            net,label=0,'Ничья! Ставка возвращена.'
        else:
            net,label=-self.bet,'Дилер победил.'
        async with lock:
            db.execute('UPDATE players SET balance=balance+? WHERE guild=? AND user=?',
                       (net,self.guild_id,self.user_id))
            db.commit()
            new_balance=account(self.guild_id,self.user_id)[0]
        for child in self.children:
            child.disabled=True
        self.stop()
        await interaction.response.edit_message(
            embed=self.make_embed(True,
                f'{label}\\nОчки дилера: **{dealer_total}**\\n'
                f'Изменение: **{net:+} 🍟**\\nБаланс: **{new_balance} 🍟**'),
            view=self)

    @discord.ui.button(label='Ещё продукт',style=discord.ButtonStyle.success)
    async def hit(self,interaction,button):
        if interaction.user.id!=self.user_id:
            return await interaction.response.send_message('Это не твоя раздача.',ephemeral=True)
        if self.finished:
            return await interaction.response.send_message('Эта игра уже завершена.',ephemeral=True)
        self.hand.append(draw_food_card())
        if food_hand_value(self.hand)>21:
            return await self.settle(interaction)
        await interaction.response.edit_message(embed=self.make_embed(),view=self)

    @discord.ui.button(label='Хватит',style=discord.ButtonStyle.secondary)
    async def stand(self,interaction,button):
        if interaction.user.id!=self.user_id:
            return await interaction.response.send_message('Это не твоя раздача.',ephemeral=True)
        if self.finished:
            return await interaction.response.send_message('Эта игра уже завершена.',ephemeral=True)
        await self.settle(interaction)

    async def on_timeout(self):
        # If the player leaves the game open, automatically settle as "stand".
        if self.finished:
            return
        self.finished=True
        dealer_target=random.randint(17,21)
        while food_hand_value(self.dealer)<dealer_target:
            self.dealer.append(draw_food_card())
        p,d=food_hand_value(self.hand),food_hand_value(self.dealer)
        net=0 if p==d else (self.bet if d>21 or p>d else -self.bet) if p<=21 else -self.bet
        async with lock:
            db.execute('UPDATE players SET balance=balance+? WHERE guild=? AND user=?',
                       (net,self.guild_id,self.user_id))
            db.commit()

async def start_blackjack(i:discord.Interaction, bet:int):
    g,u=i.guild_id,i.user.id
    async with lock:
        b,*_=account(g,u)
        if bet>b:
            return await i.response.send_message(f'Не хватает картошек. Баланс: {b} 🍟',ephemeral=True)
        db.execute('UPDATE players SET balance=balance-? WHERE guild=? AND user=?',(bet,g,u))
        db.commit()
    hand=[draw_food_card(),draw_food_card()]
    dealer=[draw_food_card(),draw_food_card()]
    view=BlackjackView(g,u,bet,hand,dealer)
    if food_hand_value(hand)==21:
        dealer_target=random.randint(17,21)
        while food_hand_value(dealer)<dealer_target:
            dealer.append(draw_food_card())
        dealer_total=food_hand_value(dealer)
        net=0 if dealer_total==21 else int(bet*1.5)
        async with lock:
            db.execute('UPDATE players SET balance=balance+? WHERE guild=? AND user=?',(bet+net,g,u))
            db.commit()
            new_balance=account(g,u)[0]
        view.finished=True
        await i.response.send_message(
            embed=view.make_embed(True,
                f'Натуральное 21!\\nОчки дилера: **{dealer_total}**\\nБаланс: **{new_balance} 🍟**'),
            ephemeral=True)
    else:
        await i.response.send_message(embed=view.make_embed(),view=view,ephemeral=True)


@bot.tree.command(name='blackjack',description='Сыграть в двадцать одно на продуктах')
@app_commands.guild_only()
@app_commands.describe(bet='Ставка в виртуальных картошках')
async def blackjack(i:discord.Interaction,bet:app_commands.Range[int,50,10000]):
    await start_blackjack(i,bet)


@bot.tree.command(name='balance',description='Проверить баланс')
@app_commands.guild_only()
async def bal_cmd(i:discord.Interaction): await balance(i)
@bot.tree.command(name='daily',description='Получить бесплатный бонус')
@app_commands.guild_only()
async def daily_cmd(i:discord.Interaction): await daily(i)
@bot.tree.command(name='profile',description='Личная статистика')
@app_commands.guild_only()
async def profile(i:discord.Interaction):
    b,d,s,j,r=account(i.guild_id,i.user.id); await i.response.send_message(embed=embed('👤 Профиль',f'Баланс: {b} 🍟\nВращений: {s}\nДжекпотов: {j}\nТитул: {r or "Новичок"}'),ephemeral=True)
async def send_top(i:discord.Interaction):
    rows=db.execute(
        'SELECT user,balance FROM players WHERE guild=? ORDER BY balance DESC',
        (i.guild_id,)
    ).fetchall()
    visible=[]
    guild=i.guild
    for user_id,balance_value in rows:
        try:
            member = guild.get_member(user_id) if guild else None
            if member is None and guild:
                member = await guild.fetch_member(user_id)
            if member and is_casino_admin(member):
                continue
        except discord.NotFound:
            pass
        except discord.HTTPException:
            # If Discord cannot verify a member, omit the row rather than risk listing an admin.
            continue
        visible.append((user_id,balance_value))
        if len(visible)>=10:
            break
    text='\\n'.join(f'{k}. <@{u}> — {b} 🍟' for k,(u,b) in enumerate(visible,1)) or 'Пока нет участников в рейтинге.'
    await i.response.send_message(embed=embed('🏆 ТОП ИГРОКОВ',text),ephemeral=True)


@bot.tree.command(name='top',description='Рейтинг игроков по балансу (администраторы скрыты)')
@app_commands.guild_only()
async def top(i:discord.Interaction):
    await send_top(i)


@bot.tree.command(name='adminbalance',description='Начислить виртуальные картошки себе (роль адмэнчик)')
@app_commands.guild_only()
@app_commands.describe(amount='Сколько картошек начислить')
async def adminbalance(i:discord.Interaction,amount:app_commands.Range[int,1,1000000]):
    if not is_casino_admin(i.user):
        return await i.response.send_message('⛔ Команда доступна только участникам с ролью **адмэнчик**.',ephemeral=True)
    async with lock:
        b,*_=account(i.guild_id,i.user.id)
        db.execute('UPDATE players SET balance=balance+? WHERE guild=? AND user=?',(amount,i.guild_id,i.user.id))
        db.commit()
        new_balance=b+amount
    await i.response.send_message(
        embed=embed('🛠️ АДМИН-НАЧИСЛЕНИЕ',f'Начислено **{amount} 🍟**.\\nТвой баланс: **{new_balance} 🍟**'),
        ephemeral=True
    )


@bot.tree.command(name='shop',description='Магазин виртуальных титулов')
@app_commands.guild_only()
@app_commands.choices(title=[app_commands.Choice(name='Король наггетсов — 500 🍟',value='Король наггетсов'),app_commands.Choice(name='Картофельный магнат — 1000 🍟',value='Картофельный магнат')])
async def shop(i:discord.Interaction,title:app_commands.Choice[str]=None):
    if title is None: return await i.response.send_message(embed=embed('🛍️ Магазин','Выбери титул через /shop.\nКороль наггетсов — 500 🍟\nКартофельный магнат — 1000 🍟'),ephemeral=True)
    cost=500 if title.value=='Король наггетсов' else 1000
    async with lock:
        b,_,_,_,r=account(i.guild_id,i.user.id)
        if r==title.value: msg='Этот титул уже активен.'
        elif b<cost: msg='Недостаточно картошек.'
        else:
            db.execute('UPDATE players SET balance=balance-?,reward=? WHERE guild=? AND user=?',(cost,title.value,i.guild_id,i.user.id)); db.commit(); msg=f'Твой новый титул: {title.value}!'
    await i.response.send_message(msg,ephemeral=True)

if __name__=='__main__':
    if not TOKEN: raise SystemExit('Set DISCORD_TOKEN')
    bot.run(TOKEN)
