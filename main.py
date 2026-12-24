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

class Menu(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label='Крутить • 50 🍟',style=discord.ButtonStyle.success,custom_id='food:spin')
    async def roll(self,i,b): await spin(i)
    @discord.ui.button(label='Баланс',style=discord.ButtonStyle.secondary,custom_id='food:balance')
    async def bal(self,i,b): await balance(i)
    @discord.ui.button(label='Бонус',style=discord.ButtonStyle.primary,custom_id='food:daily')
    async def bonus(self,i,b): await daily(i)

@bot.tree.command(name='casino',description='Открыть меню Вкусно — и слот')
@app_commands.guild_only()
async def casino(i:discord.Interaction):
    await i.response.send_message(embed=embed('🍔 ВКУСНО — И СЛОТ','🎰 Собери комбо!\nСтоимость: 50 🍟\nДва одинаковых: 100 🍟\nТри одинаковых: 500 🍟\nСтартовый баланс: 1000 🍟\nВалюта не имеет денежной стоимости.'),view=Menu(),ephemeral=True)

@bot.tree.command(name='slots',description='Крутить игровой автомат')
@app_commands.guild_only()
async def slots(i:discord.Interaction): await spin(i)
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
@bot.tree.command(name='top',description='Рейтинг по виртуальному балансу')
@app_commands.guild_only()
async def top(i:discord.Interaction):
    rows=db.execute('SELECT user,balance FROM players WHERE guild=? ORDER BY balance DESC LIMIT 10',(i.guild_id,)).fetchall(); await i.response.send_message(embed=embed('🏆 Рейтинг','\n'.join(f'{k}. <@{u}> — {b} 🍟' for k,(u,b) in enumerate(rows,1)) or 'Пока пусто.'))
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
