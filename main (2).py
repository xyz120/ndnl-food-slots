import os, sqlite3, random, time, asyncio, unicodedata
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
    if not isinstance(member, discord.Member):
        return False
    role_id = os.getenv('CASINO_ADMIN_ROLE_ID', '1585725967484068052').strip() or '1585725967484068052'
    normalize = lambda value: unicodedata.normalize('NFKC', value).strip().casefold()
    return any(str(role.id) == role_id for role in member.roles)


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
            self.tree.clear_commands(guild=None); await self.tree.sync()
        else: await self.tree.sync()
        self.add_view(Menu())
        admin_view = discord.ui.View(timeout=None)
        admin_button = discord.ui.Button(label="Админ-панель", custom_id="food:admin")
        async def admin_callback(i):
            if not is_casino_admin(i.user):
                return await i.response.send_message("Нет доступа.", ephemeral=True)
            await i.response.send_modal(AmountModal("admin"))
        admin_button.callback = admin_callback
        admin_view.add_item(admin_button)
        self.add_view(admin_view)

bot=Bot(command_prefix='!',intents=discord.Intents.default(),allowed_mentions=discord.AllowedMentions.none())

async def spin(i):
    if not i.guild_id: return await i.response.send_message('Только на сервере Discord.',ephemeral=True)
    await i.response.defer(ephemeral=True)
    g,u=i.guild_id,i.user.id
    async with lock:
        b,*_=account(g,u)
        if b<50: return await i.followup.send('Недостаточно 🍟. Забери бонус в профиле.',ephemeral=True)
        s=random.choices(SYMBOLS,k=3); n=len(set(s)); win=500 if n==1 else 100 if n==2 else 0
        db.execute('UPDATE players SET balance=balance+?, spins=spins+1,jackpots=jackpots+? WHERE guild=? AND user=?',(win-50,int(n==1),g,u)); db.commit()
        balance=b+win-50
    m=await i.followup.send(embed=embed('🎰 БИГ ДЖЕКПОТ','⬜ | ⬜ | ⬜'),view=SlotsView(),ephemeral=True,wait=True)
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

class AmountModal(discord.ui.Modal):
    amount = discord.ui.TextInput(label='Количество картошек', placeholder='Например, 100', max_length=7)
    def __init__(self, mode, choice=None):
        super().__init__(title='Начисление картошек' if mode=='admin' else 'Введите ставку')
        self.mode,self.choice=mode,choice
    async def on_submit(self,i):
        try: n=int(str(self.amount.value).strip())
        except ValueError: n=0
        lo,hi=(1,1000000) if self.mode=='admin' else (50,10000)
        if not lo<=n<=hi:
            return await i.response.send_message(f'Введите целое число от {lo} до {hi}.',ephemeral=True)
        if self.mode=='admin': await adminbalance(i,n)
        elif self.mode=='roulette': await roulette(i,self.choice,n)
        else: await start_blackjack(i,n)

class BackView(discord.ui.View):
    @discord.ui.button(label='◀ Главное меню',style=discord.ButtonStyle.secondary,row=4)
    async def back(self,i,button): await show_menu(i)

class RouletteChoiceView(BackView):
    @discord.ui.button(label='🍔 Чизбургер',style=discord.ButtonStyle.primary)
    async def cheese(self,i,button): await i.response.send_modal(AmountModal('roulette','cheese'))
    @discord.ui.button(label='🍗 Чикенбургер',style=discord.ButtonStyle.primary)
    async def chicken(self,i,button): await i.response.send_modal(AmountModal('roulette','chicken'))
    @discord.ui.button(label='💥 Бигхит',style=discord.ButtonStyle.danger)
    async def bighit(self,i,button): await i.response.send_modal(AmountModal('roulette','bighit'))

class ShopView(BackView):
    @discord.ui.button(label='Король наггетсов — 500 🍟')
    async def nuggets(self,i,button): await shop(i,'Король наггетсов')
    @discord.ui.button(label='Картофельный магнат — 1000 🍟')
    async def potato(self,i,button): await shop(i,'Картофельный магнат')

class ProfileView(BackView):
    def __init__(self,member):
        super().__init__(timeout=300)
        if is_casino_admin(member):
            button=discord.ui.Button(label='🛠 Начислить себе',style=discord.ButtonStyle.danger,row=1)
            async def callback(i):
                if not is_casino_admin(i.user): return await i.response.send_message('Нет доступа.',ephemeral=True)
                await i.response.send_modal(AmountModal('admin'))
            button.callback=callback
            self.add_item(button)
    @discord.ui.button(label='🎁 Ежедневный бонус',style=discord.ButtonStyle.success)
    async def bonus(self,i,button): await daily(i)
    @discord.ui.button(label='🛍 Магазин')
    async def store(self,i,button): await i.response.edit_message(embed=embed('🛍 Магазин','Выбери титул.'),view=ShopView())

class SlotsView(BackView):
    @discord.ui.button(label='🎰 Крутить — 50 🍟',style=discord.ButtonStyle.success)
    async def roll(self,i,button): await spin(i)

class Menu(discord.ui.View):
    def __init__(self, member=None):
        super().__init__(timeout=None)
        if is_casino_admin(member):
            button = discord.ui.Button(label='🛠 Админ-панель', style=discord.ButtonStyle.danger, row=2, custom_id='food:admin')
            async def callback(i):
                if not is_casino_admin(i.user):
                    return await i.response.send_message('Нет доступа.', ephemeral=True)
                await i.response.send_modal(AmountModal('admin'))
            button.callback = callback
            self.add_item(button)
    @discord.ui.button(label='🎰 Слоты',style=discord.ButtonStyle.success,custom_id='food:spin',row=0)
    async def roll(self,i,button): await i.response.edit_message(embed=embed('🎰 Слоты','Стоимость вращения: 50 🍟'),view=SlotsView())
    @discord.ui.button(label='🃏 Двадцать одно',style=discord.ButtonStyle.primary,custom_id='food:blackjack',row=0)
    async def blackjack_button(self,i,button): await i.response.send_modal(AmountModal('blackjack'))
    @discord.ui.button(label='🎡 Рулетка',style=discord.ButtonStyle.primary,custom_id='food:roulette',row=0)
    async def roulette_button(self,i,button): await i.response.edit_message(embed=embed('🎡 Рулетка','Выбери сектор, затем введи ставку.'),view=RouletteChoiceView())
    @discord.ui.button(label='👤 Профиль',custom_id='food:profile',row=1)
    async def profile_button(self,i,button):
        b,d,s,j,r=account(i.guild_id,i.user.id)
        await i.response.edit_message(embed=embed('👤 Профиль',f'Баланс: **{b} 🍟**\nВращений: {s}\nДжекпотов: {j}\nТитул: {r or "Новичок"}'),view=ProfileView(i.user))
    @discord.ui.button(label='🏆 Топ',custom_id='food:top',row=1)
    async def top_button(self,i,button): await send_top(i)

async def show_menu(i):
    e=embed('🍔 ВКУСНО — И СЛОТ','Выбери игру или открой профиль.\nВсе операции — через кнопки. Валюта виртуальная.')
    if i.type==discord.InteractionType.component: await i.response.edit_message(embed=e,view=Menu(i.user))
    else: await i.response.send_message(embed=e,view=Menu(i.user),ephemeral=True)

@bot.tree.command(name='casino',description='Открыть главное меню казино')
@app_commands.guild_only()
async def casino(i:discord.Interaction): await show_menu(i)

# --- БУРГЕРНАЯ РУЛЕТКА ---
async def roulette(i:discord.Interaction, choice:str, bet:int):
    g,u=i.guild_id,i.user.id
    async with lock:
        b,*_=account(g,u)
        if bet>b:
            return await i.response.send_message(f'Не хватает картошек. Баланс: {b} 🍟',ephemeral=True)
        outcome=random.choices(['cheese','chicken','bighit'],weights=[18,18,1],k=1)[0]
        names={'cheese':'🍔 ЧИЗБУРГЕР','chicken':'🍗 ЧИКЕНБУРГЕР','bighit':'💥 БИГХИТ'}
        won=choice==outcome
        gross=bet*(36 if outcome=='bighit' else 2) if won else 0
        net=gross-bet if won else -bet
        db.execute('UPDATE players SET balance=balance+? WHERE guild=? AND user=?',(net,g,u))
        db.commit()
        new_balance=b+net
    result=f'🎉 Победа! Выплата: **{gross} 🍟** (включая ставку).' if won else 'Не повезло — ставка проиграна.'
    await i.response.send_message(embed=embed('🎡 БУРГЕРНАЯ РУЛЕТКА',
        f'Ставка: **{bet} 🍟** на {names[choice]}\nВыпал сектор: **{names[outcome]}**\n'
        f'{result}\nИзменение: **{net:+} 🍟**\nБаланс: **{new_balance} 🍟**'),
        view=RouletteChoiceView(),ephemeral=True)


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
              f'(**{food_hand_value(self.hand)} очков**)\n'
              f'**Поднос дилера:** {dealer_cards}')
        if note:
            desc+='\n\n'+note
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
                       (net+self.bet,self.guild_id,self.user_id))
            db.commit()
            new_balance=account(self.guild_id,self.user_id)[0]
        for child in self.children:
            child.disabled=True
        self.stop()
        await interaction.response.edit_message(
            embed=self.make_embed(True,
                f'{label}\nОчки дилера: **{dealer_total}**\n'
                f'Изменение: **{net:+} 🍟**\nБаланс: **{new_balance} 🍟**'),
            view=BackView())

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
        net=-self.bet if p>21 else self.bet if d>21 or p>d else 0 if p==d else -self.bet
        async with lock:
            db.execute('UPDATE players SET balance=balance+? WHERE guild=? AND user=?',
                       (net+self.bet,self.guild_id,self.user_id))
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
                f'Натуральное 21!\nОчки дилера: **{dealer_total}**\nБаланс: **{new_balance} 🍟**'),
            view=BackView(),ephemeral=True)
    else:
        await i.response.send_message(embed=view.make_embed(),view=view,ephemeral=True)


async def blackjack(i:discord.Interaction,bet:app_commands.Range[int,50,10000]):
    await start_blackjack(i,bet)


async def bal_cmd(i:discord.Interaction): await balance(i)
async def daily_cmd(i:discord.Interaction): await daily(i)
async def profile(i:discord.Interaction):
    b,d,s,j,r=account(i.guild_id,i.user.id); await i.response.send_message(embed=embed('👤 Профиль',f'Баланс: {b} 🍟\nВращений: {s}\nДжекпотов: {j}\nТитул: {r or "Новичок"}'),ephemeral=True)
async def send_top(i:discord.Interaction):
    await i.response.defer(ephemeral=True,thinking=True)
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
            continue
        except discord.HTTPException:
            # If Discord cannot verify a member, omit the row rather than risk listing an admin.
            continue
        visible.append((user_id,balance_value))
        if len(visible)>=10:
            break
    text='\n'.join(f'{k}. <@{u}> — {b} 🍟' for k,(u,b) in enumerate(visible,1)) or 'Пока нет участников в рейтинге.'
    await i.followup.send(embed=embed('🏆 ТОП ИГРОКОВ',text),view=BackView(),ephemeral=True)


async def top(i:discord.Interaction):
    await send_top(i)


async def adminbalance(i:discord.Interaction,amount:app_commands.Range[int,1,1000000]):
    if not is_casino_admin(i.user):
        return await i.response.send_message('⛔ Команда доступна только участникам с ролью **адмэнчик**.',ephemeral=True)
    async with lock:
        b,*_=account(i.guild_id,i.user.id)
        db.execute('UPDATE players SET balance=balance+? WHERE guild=? AND user=?',(amount,i.guild_id,i.user.id))
        db.commit()
        new_balance=b+amount
    await i.response.send_message(
        embed=embed('🛠️ АДМИН-НАЧИСЛЕНИЕ',f'Начислено **{amount} 🍟**.\nТвой баланс: **{new_balance} 🍟**'),
        ephemeral=True
    )


async def shop(i:discord.Interaction,title:str=None):
    if title is None: return await i.response.send_message(embed=embed('🛍️ Магазин','Выбери титул в магазине.\nКороль наггетсов — 500 🍟\nКартофельный магнат — 1000 🍟'),ephemeral=True)
    cost=500 if title=='Король наггетсов' else 1000
    async with lock:
        b,_,_,_,r=account(i.guild_id,i.user.id)
        if r==title: msg='Этот титул уже активен.'
        elif b<cost: msg='Недостаточно картошек.'
        else:
            db.execute('UPDATE players SET balance=balance-?,reward=? WHERE guild=? AND user=?',(cost,title,i.guild_id,i.user.id)); db.commit(); msg=f'Твой новый титул: {title}!'
    await i.response.send_message(msg,ephemeral=True)

if __name__=='__main__':
    if not TOKEN: raise SystemExit('Set DISCORD_TOKEN')
    print("FOOD CASINO MENU v4 | admin role 1585725967484068052", flush=True)
    bot.run(TOKEN)
