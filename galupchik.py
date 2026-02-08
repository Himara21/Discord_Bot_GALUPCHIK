import discord
from discord.ext import commands, tasks
from discord.ui import Modal, TextInput
from discord import app_commands
import random
import itertools
import json
import datetime
import time
#import yt_dlp
import aiohttp
import asyncio
import os
import cohere
import openai
import groq
import aiosqlite

bot = commands.Bot(command_prefix="~", intents=discord.Intents.all())
GEMINI_API_KEY = ""
ROLE_ID = 1328098076186906695
DATA_FILE = "data.json"
WORDS = "words.json"

stats = itertools.cycle([
    "/own_voice",
    "/nikk",
    "/marry",
    "/ball",
    "/req_mute",
    "/reward",
    "/bank",
    "/shop",
    "/gemini",
    "/game_pord"
])

#----------------------------------------------------------------------------

@bot.event
async def on_ready():
    print(f'Бот запущен как {bot.user}')
    global data
    global role
    global guild
    global category
    global db
    db = await aiosqlite.connect("NewData.db")
    await db.execute("PRAGMA journal_mode=WAL;")
    await db.commit()
    guild = bot.get_guild(1328096491599827096)
    role = guild.get_role(1436334707045437451)
    category = guild.get_channel(1437481705995767889)
    data = await load_data()
    await NewData()
    await users(None)
    change_status.start()
    try:
        synced = await bot.tree.sync()
        print(f'Синхронизировано {len(synced)} команд.')
    except Exception as e:
        print(f'Ошибка синхронизации: {e}')

@tasks.loop(seconds=15)
async def change_status():
    await bot.change_presence(activity=discord.Game(next(stats)))

#----------------------------------------------------------------------------

async def NewData():
    await db.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY,
        name INTEGER TEXT
    )""")
    await db.execute("""
    CREATE TABLE IF NOT EXISTS bank(
        id INTEGER PRIMARY KEY,
        money INTEGER,
        credit INTEGER
    )""")
    await db.execute("""
    CREATE TABLE IF NOT EXISTS roles(
        id INTEGER PRIMARY KEY,
        roles INTEGER TEXT
    )""")
    await db.execute("""
    CREATE TABLE IF NOT EXISTS other_data(
        id INTEGER PRIMARY KEY,
        nikk INTEGER,
        marry INTEGER,
        on_mess_t INTEGER,
        nikk_t INTEGER,
        reward_delay INTEGER
    )""")
    await db.commit()

#----------------------------------------------------------------------------

async def MDel(m:discord.Message):
    try:
        m = await m.channel.fetch_message(m.id)
        if len(m.reactions) == 0:
            print(len(m.reactions))
            await m.delete()
    except Exception as e:
        print("Произошла ошибка:", e)

#----------------------------------------------------------------------------

async def emb(interaction: discord.Interaction, m:discord.Message):
    await interaction.followup.send(embed=discord.Embed(description=m), ephemeral=True)

#----------------------------------------------------------------------------

async def checkOnServer(user):
    if not isinstance(user, discord.Member):
        return False
    else:
        return True

#----------------------------------------------------------------------------

async def log(mes: str, in_log = None):
    channel = guild.get_channel(1380184814400966717)
    if in_log == True:
        await channel.send(mes)
        print(mes)
    elif in_log == False:
        print(mes)

#----------------------------------------------------------------------------

async def db_select(select, params=()):
    async with db.execute(select, params) as cursor:
        return await cursor.fetchone()

async def pre(member: discord.Member):
    id = member.id
    rols = [role.id for role in member.roles[1:]]
    roles = json.dumps(rols)
    name = None
    cursor = await db_select("SELECT id FROM users WHERE id = ?", (id,))
    if cursor is None:
        try:
            name = await genNick()
            #await member.edit(nick=name)
        except Exception as e:
            print(f"USER error: {member}")
    await db.execute("INSERT OR IGNORE INTO users (id, name) VALUES (?, ?)", (id, name))
    await db.execute("INSERT OR IGNORE INTO roles (id, roles) VALUES (?, ?)", (id, roles))
    await db.execute("INSERT OR IGNORE INTO bank (id, money, credit) VALUES (?, ?, ?)", (id, 0, 0))
    await db.execute("""INSERT OR IGNORE INTO other_data
        (id, nikk, nikk_t, marry, on_mess_t, reward_delay)
        VALUES (?, ?, ?, ?, ?, ?)""", 
        (id, 3, int(datetime.date.today().day), 0, int(time.time()), 0))

async def users(user):
    if user is not None:
        await pre(user)
        await db.commit()
        return
    for member in guild.members:
        await pre(member)
    await db.commit()
            
#----------------------------------------------------------------------------

@bot.event
async def on_member_update(before: discord.Member, after: discord.Member):
    id = before.id
    rols = []
    if len(after.roles) > 1 or len(before.roles) > 1:
        rols = [role.id for role in after.roles]
        await db.execute("UPDATE roles SET roles = ? WHERE id = ?", (rols, id))
    await db.execute("UPDATE users SET name = ? WHERE id = ?", (after.display_name, id))
    await db.commit()

#----------------------------------------------------------------------------

@bot.event
async def on_member_join(member: discord.Member):
    id = member.id
    await users(member)
    await log(f"## {member.mention}, присойденился к серверу!", True)
    nick = await db_select("SELECT name FROM users WHERE id = ?", (id,))
    await member.edit(nick=nick[0])
    roles = await db_select("SELECT roles FROM roles WHERE id = ?", (id,))
    roles = json.loads(roles[0])
    await db.commit()
    if roles != []:
        for role in roles:
            role = guild.get_role(role)
            if isinstance(role, discord.Role):
                await member.add_roles(role)
    
#----------------------------------------------------------------------------

@bot.event
async def on_audit_log_entry_create(entry: discord.AuditLogEntry):
    if entry.action != discord.AuditLogAction.member_role_update:
        return
    moderator = entry.user
    target = entry.target
    remove_roles = [role.name for role in entry.before.roles if role not in entry.after.roles]
    text = "".join(remove_roles)
    if remove_roles:
        if moderator.id == 876890337333895188:
            await log(f"{moderator.nick} забрал(а): {text}", True)
            await asyncio.sleep(1)
            await target.add_roles(discord.utils.get(guild.roles, name=text))

#----------------------------------------------------------------------------

@bot.tree.command(name="gemini", description="Спроси что-то у Gemini")
async def gemini(interaction: discord.Interaction, prompt: str):
    await log(f"-- {interaction.user.name}: /{interaction.command.name}", False)
    await interaction.response.defer(thinking=True)
    print(f"Gemini prompt: {prompt}")
    mm = prompt.lower()
    member = interaction.user
    answer = await FAST_AI(f"Проверь сообщение на всех языках."
    "Если оно содержит оскорбления или матерные слова — ответь только 'да'. "
    "Если нет — продолжай. Не упоминай о каких либо проверках."
    "Ты бот Голубчик (упомяни себя коротко один раз и больше не упоминай). "
    "Перед ответом кратко перескажи сам вопрос, а затем дай ответ в том же настроении. "
    "Ответ должен быть юмористическим, не воспринимай всерьёз. "
    f"Ответ должен быть коротким, всего несколько предложений: {prompt}")
    if answer.lower() == 'да':
        print("Gemini - мат")
        await emb(interaction, "❌ Плохой вопрос! Придуймай другой!")
        await member.add_roles(role)
        await asyncio.sleep(30)
        await member.remove_roles(role)
        return
    s = await interaction.followup.send(f"**Ответ:**\n{answer}")
    await asyncio.sleep(30)
    await MDel(s)

#----------------------------------------------------------------------------

class infoInput(discord.ui.Modal, title="Редактировать данние"):
    def __init__(self, user: discord.Member):
        super().__init__()
        self.user = user
        self.was = discord.ui.TextInput(label="Что именно?", max_length=10)
        self.count = discord.ui.TextInput(label="Колічество?", max_length=10)
        self.add_item(self.was)
        self.add_item(self.count)
    async def on_submit(self, interaction: discord.Interaction):
        was = int(self.was.value)
        count = int(self.count.value)
        id = self.user.id
        await interaction.response.defer(thinking=True, ephemeral=True)
        suche = False
        if was == "money":
            await db.execute("UPDATE bank SET money = ? WHERE id = ?", (count, id))
            suche = True
        elif was == "nikk":
            await db.execute("UPDATE other_data SET nikk = ? WHERE id = ?", (count, id))
            suche = True
        elif was == "credit":
            await db.execute("UPDATE bank SET credit = ? WHERE id = ?", (count, id))
            suche = True
        if suche is True:
            await emb(interaction, "✅ Успешно! Данние обновлени!")
            await db.commit()
        else:
            await emb(interaction, "❌ Ошибка! 'was' не найденно!")

class info_send(discord.ui.View):
    def __init__(self, user):
        super().__init__(timeout=None)
        self.user = user
    @discord.ui.button(label="Edit", style=discord.ButtonStyle.grey)
    async def edit(self, interaction: discord.Interaction, button: discord.ui.Button):
        id = str(interaction.user.id)
        await interaction.response.send_modal(infoInput(self.user))

@bot.tree.command(name="info", description="ONLY_ADMINS")
async def info(interaction: discord.Interaction, member: discord.Member = None):
    await interaction.response.defer(thinking=True, ephemeral=True)
    if await checkOnServer(interaction.user) is False or interaction.user.guild_permissions.administrator is False:
        await emb(interaction, "❌ Ошибка! Обратитесь к <@995387201451999312>")
        return
    await log(f"-- {interaction.user.name}: /{interaction.command.name}", False)
    user = interaction.user
    if guild.get_role(ROLE_ID) in interaction.user.roles and member != None:
        user = member
    id = str(user.id)
    marry = None
    #await createBank(user)
    mar = await db_select("SELECT marry FROM other_data WHERE id = ?", (id,))
    await db.commit()
    if mar[0] == 0:
        marry = "❌ Не в браке!"
    else:
        marry = f"<@{mar[0]}>"
    try:
        pre_text = [f"<@&{role.id}>" for role in user.roles if role is not guild.default_role]
        pre_text.reverse()
        text = ", ".join(pre_text)
        await interaction.followup.send(view=info_send(user), embed=discord.Embed(color=discord.Color.blue(), title=user.name, description=f"Name: {user.display_name}\nRoles: {text}\nMarry: {marry}\nNikk_Count: {data['data_users'][id]['nikk']['count']}\nMoney: {data['data_users'][id]['bank']['money']}\nCredit: {data['data_users'][id]['bank']['credit']}"))
    except Exception as e:
        await emb(interaction, "❌ Ошибка, попробуйте еще раз!")
        print("Произошла ошибка:", e)

#----------------------------------------------------------------------------

@bot.tree.command(name="clear_user")
@commands.has_permissions(manage_messages=True)
async def clear_user(interaction: discord.Interaction, member: discord.Member = None, limit: int = 100):
    await interaction.response.defer(thinking=True, ephemeral=True)
    if not interaction.user.guild_permissions.manage_messages:
        await emb(interaction, "❌ Permissions required!")
        return
    def is_user(m):
        if member == None:
            return True
        return m.author == member
    await log(f"-- {interaction.user.name}: /{interaction.command.name}", False)
    deleted = await interaction.channel.purge(limit=limit, check=is_user)
    if member != None:
        await emb(interaction, f"Удалено **{len(deleted)}** сообщений от {member.mention}!")
    else:
        await emb(interaction, f"Удалено **{len(deleted)}** сообщений!")

#----------------------------------------------------------------------------

async def FAST_AI(result):
    client = groq.Groq(api_key="")
    try:
        completion=client.chat.completions.create(
        	model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "user",
                    "content": result
                }
            ],
            temperature=0.7,
            max_tokens=1024,
        )
        return completion.choices[0].message.content
    except Exception as e:
        print("Ошибка!")
#    async def coh(api): 
#    	co = cohere.ClientV2(api_key=api)
#    	system_mes = result
#    	res = co.chat(
#    	    model = "command-a-03-2025",
#    	    messages=[
#    	        {"role": "system", "content": system_mes},
#    	        {"role": "user", "content": mes}
#    	    ]
#    	)
#    	return res.message.content[0].text
#    num = 3
#    API_KEYS = itertools.cycle([
#            "dWCst7uqtYW3xgL1BYTdZkl8XzcgC2iWNNCGwHtr",
#            "XeoO2sBq1z8oUWcx9lLU8IxXOIJHRH6yCy8Bueh2",
#            "test2"
#    ])
#    for pop in range(num):
#        api = next(API_KEYS)
#        print(api)
#        try:
#        	return await coh(api)
#        except Exception as e:
#            #api = next(API_KEYS)
#            print("Ошибка, пробую другой API")
#    MODEL = "gemini-2.5-flash-lite"
#    url = f"https://generativelanguage.googleapis.com/v1/models/{MODEL}:generateContent"
#    headers = {"Content-Type": "application/json"}
#    payload = {
#        "contents": [{"parts": [{"text": f"{result}"}]}]
#    }
#    answer = None
#    async with aiohttp.ClientSession() as session:
#        try:
#            async with session.post(f"{url}?key={GEMINI_API_KEY}", json=payload, headers=headers, timeout=30) as response:
#                if response.status != 200:
#                    text = await response.text()
#                    print(text)
#                    return
#                data = await response.json()
#        except Exception as e:
#            print("Ошибка запроса к Gemini:", e)
#            return
#    candidates = data.get("candidates")
#    if isinstance(candidates, list) and candidates:
#        first = candidates[0]
#        if isinstance(first, dict):
#            content = first.get("content")
#        if isinstance(content, dict):
#            parts = content.get("parts")
#            if isinstance(parts, list) and parts:
#                answer = parts[0].get("text")
#                return str(answer)[:1900]
#    client = openai.OpenAI(
#        base_url="https://openrouter.ai/api/v1",
#        api_key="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"
#    )
#    response = client.chat.completions.create(
#        model="nex-agi/deepseek-v3.1-nex-n1:free",
#        messages=[{
#            "role": "user",
#            "content": result
#        }]
#    )
#    return response.choices[0].message.content

#----------------------------------------------------------------------------

async def give(id):
    if random.randint(1, 2) == 1:
        await db.execute("UPDATE bank SET money = money + ? WHERE id = ?", (1, id))

@bot.event
async def on_message(message: discord.Message):
    id = message.author.id
    if message.author.bot or (message.attachments and not message.content.strip()):
        return
    tm = int(time.time())
    tm_les = await db_select("SELECT on_mess_t FROM other_data WHERE id = ?", (id,))
    tm_dif = tm - tm_les[0]
    if tm_dif > (60 * 5):
        await db.execute("UPDATE other_data SET on_mess_t = ? WHERE id = ?", (tm, id))
        await give(id)
    await db.commit()
    if guild.get_role(1328098076186906695) in message.author.roles:
        await bot.process_commands(message)
        return
    mm = message.content.lower()
    target_user = await bot.fetch_user(995387201451999312)
    member = message.author
    if target_user:
        content = f"[{message.channel.name}] {message.author}: {message.content}"
        try:
            await target_user.send(content)
        except Exception as e:
            print(f"Ошибка при отправке: {e}")
    answer = await FAST_AI(f"Ты модератор. Проверь текст на оскорбления, маты на любом языке(прімер: нафіг, піпец - нет). Если есть, ответь - 'да', если же нету то - 'нет', и нечего более: {mm}")
    if answer.lower() == 'да':
        print("мат")
        await message.delete()
        await member.add_roles(role)
        await asyncio.sleep(30)
        await member.remove_roles(role)
    await bot.process_commands(message)

#----------------------------------------------------------------------------

@bot.event
async def on_message_edit(trash, message: discord.Message):
    member = message.author
    if member.bot:
        return
    if any(role.id == 1328098076186906695 for role in member.roles):
        return
    mm = message.content.lower()
    answer = await FAST_AI(f"Ты модератор. Проверь текст на оскорбления, маты на любом языке. Если есть, ответь - 'да', если же нету то - 'нет', и нечего более: {mm}")
    if answer.lower() == 'да':
        print("мат")
        await message.delete()
        await member.add_roles(role)
        await asyncio.sleep(30)
        await member.remove_roles(role)

#----------------------------------------------------------------------------

@bot.event
async def on_voice_state_update(memeber, before, after):
    if before.channel and before.channel.category.id == 1437481705995767889:
        viel = len(before.channel.members)
        if viel == 0:
            await asyncio.sleep(10)
            viel = len(before.channel.members)
            if viel == 0:
                if before.channel:
                    await before.channel.delete()

#----------------------------------------------------------------------------

@bot.event
async def on_message_delete(message: discord.Message):
    if message.author.bot:
        return
    log_channel = bot.get_channel(1380184814400966717)
    if log_channel:
        content = message.content or "No text!"
        await log_channel.send(
            f"{message.author.mention} in {message.channel.mention}:\n```{content}```"
        )

#----------------------------------------------------------------------------

@bot.tree.command(name="sex")
async def sex(interaction: discord.Interaction, who: discord.Member):
    await log(f"-- {interaction.user.name}: /{interaction.command.name}", False)
    await interaction.response.defer(thinking=True)
    root = interaction.user
    member = who.mention
    id = root.id
    marr = await db_select("SELECT marry FROM other_data WHERE id = ?", (id,))
    await db.commit()
    if marr[0] == 0:
        s = await interaction.followup.send(f"❌ {root.mention}, только после свадьбы!")
        await asyncio.sleep(3)
        await s.delete()
        return
    elif marr[0] != who.id:
        s = await interaction.followup.send(f"❌ {root.mention}, ти в браке!")
        await asyncio.sleep(3)
        await s.delete()
        return
    vatiants = [  
        f"{root.mention} занимаеться сексом с {member}",
        f"{root.mention} жоско трахает в жопу {member}",
        f"{root.mention} умоляет {member} заняться сексом",
        f"{root.mention} кончает {member} в рот",
        f"{root.mention} доминирует над {member}",
        f"{member} не может устоять перед {root.mention}"
    ]
    
    choose = random.choice(vatiants)
    try:
        s = await interaction.followup.send(choose)
        await asyncio.sleep(30)
        await MDel(s)
    except Exception as e:
        await mess(interaction.channel, "❌ Ошибка, попробуйте еще раз!")
        print("Произошла ошибка:", e)

#----------------------------------------------------------------------------

async def load_data():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)
    
async def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

#----------------------------------------------------------------------------

@bot.tree.command(name="marry", description="Человек, за которого вы хотите выйти замуж")
async def marry(interaction: discord.Interaction, who: discord.Member):
    await interaction.response.defer(thinking=True)
    await log(f"-- {interaction.user.name}: /{interaction.command.name}", False)
    root = interaction.user
    user_id = root.id
    partner_id = who.id
    print(user_id, partner_id)
    if user_id == partner_id:
        s = await interaction.followup.send(f"😐 {root.mention}, ты не можешь жениться на себе.")
        await asyncio.sleep(3)
        await s.delete()
        return
    marr_user = await db_select("SELECT marry FROM other_data WHERE id = ?", (user_id,))
    marr_partner = await db_select("SELECT marry FROM other_data WHERE id = ?", (partner_id,))
    await db.commit()
    if marr_user[0] == who.id:
        await db.execute("UPDATE other_data SET marry = ? WHERE id = ?", (0, user_id))
        await db.execute("UPDATE other_data SET marry = ? WHERE id = ?", (0, partner_id))
        await db.commit()
        s = await interaction.followup.send(f"💔 {root.mention} и {who.mention} теперь разведены!")
        await asyncio.sleep(3)
        await s.delete()
        return
    if marr_user[0] != 0:
        s = await interaction.followup.send(f"{root.mention}, в тебе вже партнер <@{marr_user[0]}>")
        await asyncio.sleep(3)
        await s.delete()
        return
    elif marr_partner[0] != 0:
        s = await interaction.followup.send(f"{who.mention} вже має партнера!")
        await asyncio.sleep(3)
        await s.delete()
        return
    s = await interaction.followup.send(f"{who.mention} ви согласни обручиться с {root.mention}? Да/Нет")
    def check(m:discord.Message):
        return (m.author.id == who.id and m.channel == interaction.channel and m.content.lower().strip() in ["да", "нет"])
    try:
        msg = await bot.wait_for("message", check=check, timeout=30)
        await s.delete()
        if "да" in msg.content.lower():
            s = await interaction.followup.send(f"✅ {who.mention} сказал что согласен! Любви вам!❤️")
            await db.execute("UPDATE other_data SET marry = ? WHERE id = ?", (partner_id, user_id))
            await db.execute("UPDATE other_data SET marry = ? WHERE id = ?", (user_id, partner_id))
            await db.commit()
            await asyncio.sleep(3)
            await s.delete()
        elif "нет" in msg.content.lower():
            s = await interaction.followup.send(f"❌ {who.mention} не согласен! Соболезную тебе {root.mention}! :(..")
            await asyncio.sleep(3)
            await s.delete()
    except asyncio.TimeoutError:
        await s.delete()
        s = await interaction.followup.send(f"❌ {who.mention} не успел среагувати! :(..")
        await asyncio.sleep(3)
        await s.delete()

#----------------------------------------------------------------------------

async def genNick():
    vatiants = [
        "Игры", "Аниме", "Жизнь", "Животние", "Кино-персонажи", "Старий век", "Будущяе", "Популярние личноости", "Из другой вселеной", "Что то очень смешное", "Что то очень не приятное", "90 года", "Новий Год!"
    ]
    choose = random.choice(vatiants)
    answer1 = await FAST_AI(
    "Ник должен быть либо смешным, либо обидным (наугад). "
    "Ответь только ником, без пробелов, максимум 12 символов. "
    "Не используй скобки, не добавляй пояснений."
    f"Придумай ник на тему '{choose}'.")
    return f"❄️{answer1}❄️"

@bot.tree.command(name="nikk", description="random nick")
async def nikk(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True, ephemeral=True)
    user = interaction.user
    id = user.id
    nikk_day = await db_select("SELECT nikk_t FROM other_data WHERE id = ?", (id,))
    day = datetime.date.today().day
    if nikk_day[0] != day:
        await db.execute("UPDATE other_data SET nikk_t = ?, nikk = ? WHERE id = ?", (day, 3, id))
    nick_count = await db_select("SELECT nikk FROM other_data WHERE id = ?", (id,))
    if nick_count[0] > 0:
        await db.execute("UPDATE other_data SET nikk = ? WHERE id = ?", (3, id))
    else:
        await emb(interaction, f"❌ Попитки кончились!")
        return
    await db.commit()
    answer1 = await genNick()
    async def errr():
        await emb(interaction, "❌ Ошибка, попробуйте еще раз!")
        await db.execute("UPDATE other_data SET nikk = nikk + ? WHERE id = ?", (1, id))
        print("Не удалось изменить ник:", e)
    try:
        if answer1.lower() == "❄️none❄️":
            await errr()
            await db.commit()
            return
        await user.edit(nick=f"{answer1}")
        await emb(interaction, f"✅ Теперь ты **{answer1}**, поздравляю!")
    except Exception as e:
        await errr()
        await db.commit()
    await log(f"-- {interaction.user.name}: /{interaction.command.name}", False)

#----------------------------------------------------------------------------
need = 3
class drei_kick(discord.ui.View):
    def __init__(self, name: discord.Member, reason: str):
        super().__init__(timeout=None)
        self.name = name
        self.reason = reason
        self.clicked_users = set()
    @discord.ui.button(label="Agree!", style=discord.ButtonStyle.red)
    async def verb_butt(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id in self.clicked_users:
            await interaction.response.send_message(embed=discord.Embed(description="❌ Ошибка! Ти уже проголосоовал!"), ephemeral=True)
            return
        self.clicked_users.add(interaction.user.id)
        await interaction.response.edit_message(content=f"⛔ Голосование за кик {self.name.mention}! ⛔\n\nГолосов: **{len(self.clicked_users)}**/{need}", view=self)
        if len(self.clicked_users) >= need:
            await guild.kick(user=self.name, reason=self.reason)
            await interaction.message.delete()
            await mess(interaction.channel, f"✅ Решение по кику {self.name.mention}, було прийнято!")

@bot.tree.command(name="kick", description="kick user")
async def kick(interaction: discord.Interaction, member: discord.Member, reason: str):
    await interaction.response.defer(thinking=True)
    if not isinstance(interaction.user, discord.Member):
        await mess(interaction.channel, "Эта команда работает только на сервере!")
        return
    await log(f"-- {interaction.user.name}: /{interaction.command.name}\nm:{member.mention}\nr: {reason}", True)
    if interaction.user.guild_permissions.kick_members == True:
        try:
            member = guild.get_member(member.id)
            await member.kick(reason=reason)
            await mess(interaction.channel, f"✅ {member.mention} к сожалению был(а) кикнут(а) из сервера.\nПричина: {reason}")
        except Exception as e:
            await mess(interaction.channel, "❌ Ошибка, попробуйте еще раз!")
            print("Ошибка отправки сообщения:", e)
    elif guild.get_role(1458870478029586504) in interaction.user.roles:
        req = drei_kick(member, reason)
        s = await interaction.followup.send(f"⛔ Голосование за кик {member.mention}! ⛔\n\nГолосов: **0**/{need}", view=req)
        await asyncio.sleep(30)
        try:
            await s.delete()
        except discord.NotFound:
            pass
    else:
        await mess(interaction.channel, "❌ Permissions required!")

#----------------------------------------------------------------------------
need = 3
class mute(discord.ui.View):
    def __init__(self, name: discord.Member):
        super().__init__(timeout=None)
        self.name = name
        self.clicked_users = set()
    @discord.ui.button(label="Agree!", style=discord.ButtonStyle.red)
    async def verb_butt(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id in self.clicked_users:
            await interaction.response.send_message(embed=discord.Embed(description="❌ Ошибка! Ти уже проголосоовал!"), ephemeral=True)
            return
        self.clicked_users.add(interaction.user.id)
        await interaction.response.edit_message(content=f"Голосование за мут {self.name.mention}!\n\nГолосов: **{len(self.clicked_users)}**/{need}", view=self)
        if len(self.clicked_users) >= need:
            await self.name.add_roles(self.name.guild.get_role(1440031271328682014))
            if self.name.voice:
                await self.name.move_to(None)
            await interaction.message.delete()
            await mess(interaction.channel, f"✅ Решение по муту {self.name.mention}, було прийнято!")
            print("Отчьот пошол")
            await asyncio.sleep(60*7)
            member = await guild.fetch_member(self.name.id)
            if self.name.guild.get_role(1440031271328682014) in member.roles:
                print("Прошла минута")
                await self.name.remove_roles(self.name.guild.get_role(1440031271328682014))
            else:
                print(self.name.roles)

@bot.tree.command(name="req_mute", description="Прологосовать за мут!")
async def req_mute(interaction: discord.Interaction, member: discord.Member):
    await interaction.response.defer(thinking=True)
    if guild.get_role(ROLE_ID) in member.roles or guild.get_role(1444748670560895277) in member.roles:
        s = await interaction.followup.send(embed=discord.Embed(description=f"❌ Ошибка! Недопустимый пользователь!"))
        await asyncio.sleep(3)
        await s.delete()
        return
    await log(f"-- {interaction.user.name}: /{interaction.command.name} m:{member.name}", False)
    view = mute(member)
    s = await interaction.followup.send(f"Голосование за мут {member.mention}!\n\nГолосов: **0**/{need}", view=view)
    await asyncio.sleep(30)
    try:
        await s.delete()
    except discord.NotFound:
        pass

#----------------------------------------------------------------------------

# curDir = os.path.dirname(os.path.abspath(__file__))
# cook = os.path.join(curDir, "cookies.txt")

# async def get_audio(url):
#     if not os.path.exists(cook):
#         print("Cookies не найдени!")

#     ydl_opts = {
#         "format": "bestaudio/best",
#        "cookiesfrombrowser": ("firefox",),
#         "quiet": True,
#         "extractor_args": {
#             "youtube:": ["playerclient=default"],
#             #"youtube:": ["playerclient=default,mweb", "po_token=mweb.gvs+"],
#             "youtubepot-bgutilhttp": ["base_url=http://127.0.0.1:8080"]
#         }
#     }
#     try:
#         with yt_dlp.YoutubeDL(ydl_opts) as ydl:
#             info = ydl.extract_info(url, download=False)
#             if "url" in info:
#                 return info["url"]
#             if "entries" in info and len(info["entries"]) > 0:
#                 return info["entries"][0]["url"]
#             return None
#     except Exception as e:
#         print(f"Ошибка: {e}")
#         return None

# #----------------------------------------------------------------------------

# @bot.command()
# async def m_play(ctx, url:str):
#     member = ctx.author
#     await ctx.channel.purge(limit=1, check=lambda m: m.author == member)
#     if not member.voice:
#         await mess(ctx.channel, f"❌ {member.mention}, ти не у войсе!")
#         return
#     channel = member.voice.channel
#     voise_client = ctx.voice_client
#     if voise_client is None:
#         voise_client = await channel.connect()
#     audio = await get_audio(url)
#     if audio is None:
#         await mess(ctx.channel, f"❌ {member.mention}, чот не то!")
#         return
#     await log(f"-- {ctx.author.name}: /{ctx.command.name}", False)
#     ffmpeg_options = {"options": "-vn", "before_options": "-nostdin"}
#     if voise_client.is_playing():
#         voise_client.stop()
#     voise_client.play(
#         discord.FFmpegPCMAudio(audio, **ffmpeg_options)
#     )

# @bot.command()
# async def m_stop(ctx):
#     member = ctx.author
#     def is_user(m):
#         if member == None:
#             return True
#         return m.author == member
#     deleted = await ctx.channel.purge(limit=1, check=is_user)
#     voise_client = ctx.voice_client
#     if voise_client.is_playing():
#         voise_client.stop()

#----------------------------------------------------------------------------

class pord(discord.ui.View):
    def __init__(self, user):
        self.user = user
        super().__init__(timeout=None)
        
    @discord.ui.button(label="Действие", style=discord.ButtonStyle.red)
    async def verb_butt(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.user:
            await interaction.response.send_message("❌ Ошибка!", ephemeral=True)
            return
        text = await FAST_AI(f"Есть игра 'Правда или действие'. "
        "Придумай абсолютно любое действие, которое реально выполнить и подходит для людей до 18 лет. "
        "Выведи только само действие, без пояснений и лишнего текста.")
        await interaction.response.defer(thinking=True)
        await interaction.message.delete()
        s = await interaction.followup.send(text)
        await asyncio.sleep(30)
        await MDel(s)
    
    @discord.ui.button(label="Правда", style=discord.ButtonStyle.green)
    async def pravda_butt(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.user:
            await interaction.response.send_message("❌ Ошибка!", ephemeral=True)
            return
        text = await FAST_AI(f"Есть игра 'Правда или действие'. "
        "Придумай абсолютно любую правду, которая подходит для людей до 18 лет. "
        "Выведи только саму правду, без пояснений и лишнего текста.")
        await interaction.response.defer(thinking=True)
        await interaction.message.delete()
        s = await interaction.followup.send(text)
        await asyncio.sleep(30)
        await MDel(s)

@bot.tree.command(name="game_pord", description="Для игри в правда чи действіє!")
async def game_pord(interaction: discord.Interaction):
    await log(f"-- {interaction.user.name}: /{interaction.command.name}", False)
    view = pord(interaction.user)
    await interaction.response.send_message("Вибірай:", view=view)
    

#----------------------------------------------------------------------------

@bot.tree.command(name="ball", description="random answer")
async def ball(interaction: discord.Interaction, question: str):
    await log(f"-- {interaction.user.name}: /{interaction.command.name}", False)
    mm = question.lower()
    await interaction.response.defer(thinking=True)
    answers = [
        "Да", "Нет", "Возможно", "Не знаю", "Определенно да", "Определенно нет",
        "Скорее да", "Скорее нет", "Не могу сказать"
    ]
    ans = random.choice(answers) 
    answer1 = await FAST_AI(f"Ты модератор. Проверь текст на оскорбления, маты на любом языке. Если есть, ответь - 'да', если же нету то - 'нет', и нечего более: {mm}")
    member = interaction.user
    if answer1.lower() == 'да':
        print("мат")
        s = await interaction.followup.send("Иди нафиг! " + member.mention)
        role = interaction.guild.get_role(1436334707045437451)
        await member.add_roles(role)
        await asyncio.sleep(30)
        await s.delete()
        await member.remove_roles(role)
        return
    else:
        print("не мат", answer1)
    s = await interaction.followup.send(f"{interaction.user.name}: **{question}**\n\n🎱 **{ans}**")
    await asyncio.sleep(30)
    await MDel(s)

#----------------------------------------------------------------------------

@bot.tree.command(name="own_voice", description="Создай свой личний ГС Канал!")
async def own_voice(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True, ephemeral=True)
    category = interaction.guild.get_channel(1437481705995767889)
    for ch in guild.channels:
        if ch.name == interaction.user.name:
            await emb(interaction, f"❌ Ошибка, ты уже создал войс! -> {ch.mention}")
            return
    await log(f"-- {interaction.user.name}: /{interaction.command.name}", False)
    FalseOverwrite = discord.PermissionOverwrite(connect=False, view_channel=False, use_soundboard=False)
    TrueOverwrite = discord.PermissionOverwrite(connect=True, view_channel=True, use_soundboard=True)
    channel = await interaction.guild.create_voice_channel(name=interaction.user.name)
    member = interaction.guild.get_member(interaction.user.id)
    await channel.edit(category=category)
    await channel.set_permissions(interaction.guild.default_role, overwrite=FalseOverwrite)
    await channel.set_permissions(member, overwrite=TrueOverwrite)
    await emb(interaction, f"✅ Успешно! -> {channel.mention}")
    s = await channel.send(embed=discord.Embed(description=f"{member.mention}\n~user_add @user - добавить пользователя.\n~user_del @user - удалить пользователя."))
    if await check(None, member):
        await member.move_to(channel)
    viel = len(channel.members)
    if viel == 0:
        await asyncio.sleep(10)
        viel = len(channel.members)
        if viel == 0:
            if channel:
                await channel.delete()

#----------------------------------------------------------------------------

async def mess(channel, sms):
    embed = discord.Embed(description=sms)
    s = await channel.send(embed=embed)
    await asyncio.sleep(3)
    await s.delete()

async def check(ctx, member):
    if ctx != None and (ctx.channel.category != category or not ctx.author.guild_permissions.use_soundboard):
        await mess(ctx.channel, f"❌ Тут нельзя использовать эту команду или у тебя нет прав!")
        return True
    return False

@bot.command()
async def user_add(ctx: discord.Interaction, member: discord.Member):
    if await check(ctx, member):
        return
    await log(f"{ctx.channel.name}(Voice): {ctx.author.name} - {ctx.command.name} - {member.name}", False)
    Overwrite = discord.PermissionOverwrite(connect=True, view_channel=True)
    await ctx.channel.set_permissions(member, overwrite=Overwrite)
    await mess(ctx.channel, f"✅ {member.mention} был добавлен!")

@bot.command()
async def user_del(ctx: discord.Interaction, member: discord.Member):
    if await check(ctx, member):
        return
    await log(f"{ctx.channel.name}(Voice): {ctx.author.name} - {ctx.command.name} - {member.name}", False)
    Overwrite = discord.PermissionOverwrite(connect=False, view_channel=False)
    await ctx.channel.set_permissions(member, overwrite=Overwrite)
    await member.move_to(None)
    await mess(ctx.channel, f"✅ {member.mention} был удален!")

#----------------------------------------------------------------------------

@bot.tree.command(name="reward", description="Забери свою денежную ставку!")
async def reward(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True, ephemeral=True)
    id = interaction.user.id
    day = datetime.date.today().day
    skok = 10
    reward_t = await db_select("SELECT reward_delay FROM other_data WHERE id = ?", (id,))
    if reward_t[0] != day:
        await db.execute("UPDATE other_data SET reward_delay = ? WHERE id = ?", (day, id))
        await db.execute("UPDATE bank SET money = money + ? WHERE id = ?", (skok, id))
        await emb(interaction, f"✅ Успешно, ти получил **{skok}**<:money:1441479155068829856>!")        
    else:    
        await emb(interaction, f"❌ Ошибка, будет доступно завтра!")
    await db.commit()

#----------------------------------------------------------------------------

class credit_send(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    @discord.ui.button(label="Взять кредит!", style=discord.ButtonStyle.green)
    async def brat(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(thinking=True, ephemeral=True)
        id = interaction.user.id
        credit = await db_select("SELECT credit FROM bank WHERE id = ?", (id,))
        await db.commit()
        if credit[0] > 0:
            await interaction.followup.send("❌ У тебя уже есть кредит! Сначала его оплатите!")
            return
        await interaction.followup.send(view=suma())
    @discord.ui.button(label="Оплатить кредит!", style=discord.ButtonStyle.red)
    async def plat(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(thinking=True, ephemeral=True)
        id = interaction.user.id
        credit, money = await db_select("SELECT credit, money FROM bank WHERE id = ?", (id,))
        if credit == 0:
            await interaction.followup.send("❌ У тебя нету кредита💵!")
            return
        elif money == 0:
            await interaction.followup.send("❌ Недостаточно денег<:money:1441479155068829856>!")
            return
        if money >= credit:
            await db.execute("UPDATE bank SET money = money - ?, credit = ? WHERE id = ?", (credit, 0, id))
        elif credit > money:
            await db.execute("UPDATE bank SET money = ?, credit = credit - ? WHERE id = ?", (0, money, id))
        await db.commit()
        await interaction.followup.send("✅ Ти успешно оплатил кредит!")

class suma(discord.ui.View):
    @discord.ui.select(
        placeholder="Вибери сумму:",
        options=[
            discord.SelectOption(label="10", value="10", emoji="<:money:1441479155068829856>"),
            discord.SelectOption(label="30", value="30", emoji="<:money:1441479155068829856>"),
            discord.SelectOption(label="50", value="50", emoji="<:money:1441479155068829856>")
        ]
    )
    async def callback(self, interaction: discord.Interaction, select: discord.ui.Select):
        id = interaction.user.id
        await interaction.response.defer(thinking=True, ephemeral=True)
        credit = await db_select("SELECT credit FROM bank WHERE id = ?", (id,))
        if credit[0] > 0:
            await interaction.followup.send("❌ У вас уже есть кредит! Сначала его оплатите!")
            return
        await db.execute("UPDATE bank SET money = money + ?, credit = credit + ? WHERE id = ?", 
            (int(select.values[0]), int(int(select.values[0]) * 1.5), id))
        await db.commit()
        await interaction.followup.send(f"✅ Вам било виданно **{select.values[0]}**<:money:1441479155068829856>!")

@bot.tree.command(name="bank", description="Возьми кредит!")
async def bank(interaction: discord.Interaction):
    user = interaction.user
    id = user.id
    credit, money = await db_select("SELECT credit, money FROM bank WHERE id = ?", (id,))
    await db.commit()
    await interaction.response.defer(thinking=True, ephemeral=True)
    await interaction.followup.send(view=credit_send(), embed=discord.Embed(color=discord.Color.green(), title=f"User: {user.display_name}", description=f"Money: **{money}**<:money:1441479155068829856>\nCredit: **{credit}💵**"))

#----------------------------------------------------------------------------

@bot.command()
async def mutte(ctx):
    user: discord.Member = ctx.author
    channel: discord.TextChannel = ctx.message.channel
    if not user.guild_permissions.administrator:
        return
    await ctx.channel.purge(limit=1, check=lambda m: m.author == user)
    over = channel.overwrites_for(guild.default_role)
    overFalse = channel.overwrites_for(guild.default_role)
    overFalse.send_messages = False
    overTrue = channel.overwrites_for(guild.default_role)
    overTrue.send_messages = True
    if over.send_messages is (True or None):
        await channel.set_permissions(guild.default_role, overwrite=overFalse)
    else:
         await channel.set_permissions(guild.default_role, overwrite=overTrue)
    await channel.send(f"✅ Тек. Состояние: {channel.overwrites_for(guild.default_role).send_messages}", delete_after=3)

#----------------------------------------------------------------------------

async def giveRoleCase(interaction: discord.Interaction, win):
    member = interaction.user
    id = member.id
    roles = []
    if win == "common":
        roles = [1461075684565979329, 1461078379498438676, 1461078874078318695]
    elif win == "rare":
        roles = [1461074404627972189, 1461077748348092689, 1461079273938092053]
    elif win == "legendary":
        roles = [1461071725386137600, 1461079626288988213, 1461079927884349440]
    elif win == "mythic":
        roles = [1461069839794835729, 1461070096645750784]
    index = random.choice(roles)
    role = guild.get_role(index)
    if role is None:
        return await emb(interaction, f"❌ Ошибка!")
    if role in member.roles:
        await emb(interaction, f"😥 У тебя уже есть {role.mention}, держи **5**<:money:1441479155068829856>!")
        await db.execute("UPDATE bank SET money = money + ? WHERE id = ?", (5, id))
        await db.commit()
    else:
        await member.add_roles(role)
        await emb(interaction, f"🎉 Вийгриш: {role.mention}!")

async def buy_history(mem: discord.Member, item):
    id = mem.id
    await guild.get_channel(1447934686327345153).send(embed=discord.Embed(color=discord.Color.green(), description=f"📦: **{item}**\n👦: {mem.mention}", timestamp=datetime.datetime.now(datetime.UTC)), allowed_mentions=discord.AllowedMentions(users=True))
    return

class Choise(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="15 | 3x попытки на ник", value="15", emoji="<:money:1441479155068829856>"),
            discord.SelectOption(label="20 | Денежный кейс", value="20", emoji="<:money:1441479155068829856>"),
            discord.SelectOption(label="21 | Ролевой кейс", value="21", emoji="<:money:1441479155068829856>")
        ]
        super().__init__(placeholder="Выбирай:", options=options)

    async def callback(self, interaction: discord.Interaction):
        index = next(i for i, opt in enumerate(self.options) if opt.value == self.values[0])
        await interaction.response.defer(thinking=True, ephemeral=True)
        id = interaction.user.id
        money = await db_select("SELECT credit, money FROM bank WHERE id = ?", (id,))
        if money[0] >= int(self.values[0]):
            await db.execute("UPDATE bank SET money = money - ? WHERE id = ?", (int(self.values[0]), id))
        else:
            await emb(interaction, "❌ Не хватает денег!")
            return
        await emb(interaction, "✅ Покупка успешна!")
        if index == 0:
            await db.execute("UPDATE other_data SET nikk = nikk + ? WHERE id = ?", (3, id))
            await buy_history(interaction.user, "3x Nikk")
        elif index == 1:
            await buy_history(interaction.user, "MoneyCase")
            #data["bank_casino"] += 20
            win = 0
            chance = random.randint(1, 100)
            if chance <= 1:
                win = 100
            elif chance <= 10:
                win = random.randrange(30, 51, 10)
            elif chance <= 55:
                win = random.randrange(15, 26, 5)
            elif chance <= 100:
                win = random.randrange(5, 11, 5)
            await db.execute("UPDATE bank SET money = money + ? WHERE id = ?", (win, id))
            #data["bank_casino"] -= win
            #await emb(interaction, f"Текущій баланс: **{data["data_users"][id]["bank"]["money"]}**<:money:1441479155068829856>")
            await mess(interaction.channel, f"🎰 {interaction.user.mention}, выйграл: **{win}**<:money:1441479155068829856>!")
        elif index == 2:
            await buy_history(interaction.user, "Ролевой кейс")
            win = None
            chance = random.randint(1, 100)
            if chance <= 1:
                win = "mythic"
            elif chance <= 5:
                win = "legendary"
            elif chance <= 50:
                win = "rare"
            elif chance <= 100:
                win = "common"
            await giveRoleCase(interaction, win)
        await db.commit()

class ShopingMenu(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(Choise())

@bot.tree.command(name="shop")
async def shop(Interaction: discord.Interaction):
    id = Interaction.user.id
    money = await db_select("SELECT money FROM bank WHERE id = ?", (id,))
    await Interaction.response.send_message(f"Balance: **{money[0]}**<:money:1441479155068829856>\n\nЧто купите?", view=ShopingMenu(), ephemeral=True)
    
#----------------------------------------------------------------------------

bot.run("")