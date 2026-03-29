import asyncio
import logging
import random
import sqlite3
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.client.default import DefaultBotProperties

# ================= ЗАГРУЗКА ПЕРЕМЕННЫХ ОКРУЖЕНИЯ =================
load_dotenv()
TOKEN = os.getenv('BOT_TOKEN')

if not TOKEN:
    raise ValueError("⚠️ Токен бота не найден! Проверьте файл .env")

# ================= НАСТРОЙКИ =================
DB_NAME = 'predictions.db'
COOLDOWN_HOURS = 12
ORPHEUS_CHANNEL = 'https://t.me/orphean_testament'
TINKOFF_LINK = 'https://www.tbank.ru/cf/AgH1mYBgnGB'  # 🔗 Замените на вашу ссылку
CHECK_INTERVAL_MINUTES = 5

# ================= БАЗА ДАННЫХ =================
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            last_prediction_time TEXT,
            has_received_prediction INTEGER DEFAULT 0,
            notified INTEGER DEFAULT 0
        )
    ''')
    conn.commit()
    conn.close()

def get_user_data(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT last_prediction_time, has_received_prediction, notified FROM users WHERE user_id = ?', (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result if result else None

def update_user_prediction_time(user_id, time_str):
    print(f"🔵 update_user_prediction_time: user_id={user_id}, time={time_str}")
    
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR REPLACE INTO users (user_id, last_prediction_time, has_received_prediction, notified) 
        VALUES (?, ?, 1, 0)
    ''', (user_id, time_str))
    conn.commit()
    
    # 🔍 Проверка
    cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
    result = cursor.fetchone()
    print(f"🔍 После записи в БД: {result}")
    
    conn.close()

def set_user_notified(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET notified = 1 WHERE user_id = ?', (user_id,))
    conn.commit()
    conn.close()

def get_users_to_notify():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT user_id, last_prediction_time FROM users WHERE has_received_prediction = 1 AND notified = 0')
    results = cursor.fetchall()
    conn.close()
    
    users_to_notify = []
    now = datetime.now()
    
    for user_id, last_time_str in results:
        if last_time_str:
            last_time = datetime.fromisoformat(last_time_str)
            next_available_time = last_time + timedelta(hours=COOLDOWN_HOURS)
            if now >= next_available_time:
                users_to_notify.append(user_id)
    
    return users_to_notify

def check_timer(user_id):
    """🔍 Проверка таймера: возвращает (True/False, время_остатка)"""
    user_data = get_user_data(user_id)
    if user_data and user_data[0]:
        last_time = datetime.fromisoformat(user_data[0])
        next_available_time = last_time + timedelta(hours=COOLDOWN_HOURS)
        now = datetime.now()
        if now < next_available_time:
            time_left = next_available_time - now
            hours = int(time_left.total_seconds() // 3600)
            minutes = int((time_left.total_seconds() % 3600) // 60)
            return True, f"{hours} ч. {minutes} мин."
    return False, None

def fix_database():
    """🔧 Исправляет базу данных для всех, кто уже получал предсказания"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE users 
        SET has_received_prediction = 1 
        WHERE last_prediction_time IS NOT NULL
    ''')
    conn.commit()
    updated = cursor.rowcount
    conn.close()
    print(f"✅ Исправлено записей в БД: {updated}")
    return updated

# ================= ПРЕДСКАЗАНИЯ =================
PREDICTIONS = [
    "ты будешь в этом сне, до блеска обнажённая,\nдо ненависти, до бессилия — права.",
    "солнце самозванное постучится в дверь.\nно не открывай ему! видит бог, там — смерть.",
    "и быть опять: как баоцзы, как хлопок,\nсчастливый пар и лёгкий летний дождь.",
    "ты уронила нимб\nты статуя гуаньинь",
    "и обещаю бросить после третьей \"свечки\";\nтак пахнет переспевшей яблоней рассвет...",
    "голос любой\nстанет листком, отклеясь",
    "струнно заплакала нитка —\nозеро сшило песню",
    "и вдали от берегов всех\nлодка белая пропала",
    "а есть ли жизнь после смерти смерти?\nonko jotakin kuolleen kuoleman jälkeen?",
    "береги тепло молитвы алой.\nв темноте от солнца только губы.",
    "а почему б не вытащить \nкитов из человеков?",
    "слово, вставленное не на своё место,\nприложение к приложению\nк двадцати двум томам народных песен",
    "ударь по струнам, скальд, frá Siga, syni Óðins!\nведь он боится песен о любви.",
    "просто ночь, просто моря тихая скорбь;\nпросто в небе атлант, меняющий позу.",
    "кошмар это история, куда я вхожу нагим\nmea culpa моя фудзияма, моя хиросима",
    "я рисую тебе на лице веснушки,\nа они текут по щекам",
    "небо пахнет богом после бури;\nтолько бы хоть раз ещё вдохнуть.",
    "в белом море его яратама\nтонут их ятаганы",
    "и не убоялся пойти через сад,\nгде незнанье врастает в воздух",
    "видишь, как солнце входит\nв землю, как сердце — в мир?",
    "в гуще кофейной кружились планеты...\nмама сказала, мой дом — всё это.",
    "она похожа на стаю пушистых воробьёв\nв которой хочется проявиться и показаться",
    "нам — любить и тлеть, и только навсегда.\nвсё иссушит время, заберёт как дар.",
    "не забудь, прошу, \nпрозвенеть в июнь",
    "это машина размозжила тело бабочки,\nиль бабочка позволила себе разбиться?",
    "а сколько пропахших лавандой ночей они\nистро́гали пальцами, как бронза грубыми?",
    "моя кровь брусника, мне место в земле:\nизвне исторгать языка кислый стебль",
    "и под нежным северным солнцем —\nв светлое новое завтра",
    "все кохаку совершают харакири, пережив\nсвоих гейш и всякую сладость сакэ.",
    "так и я в голове сорвал уже сто концертов,\nа твои руки застыли замочком,\nне давая сорвать",
    "я вырвал листок из тетради\nи в белое вырастил дерево",
    "быть может только так и появляются в небе\nоблака, белогривые лошадки",
    "сидели и пели — наверное, летова.\nи сам уже летов бичом стал поэтому...",
    "ты говорил, что не перекопаем\nмы все песочницы — \n         такого быть не может.",
    "она растёт — угасая,\nона становится — камнем",
    "и ничто не кричит в опустевшей ночи,\nтолько свищет коса где-то в поле.",
    "послушать помолчать ногою постучать\nрасшаркаться как будто предо мной бочелли",
    "туда где бабушка готовила котлеты\nи радио шушукалось детсадом и асадовым",
    "и невидаль теперь не существует,\nи не..., и не..., и не... — их тоже нет",
    "в мире должен быть где-то снег неубранный,\nпо дорогам, как с облаков пряжа...",
    "мальчик мечтает уплыть в это море\nдалеко от плюющихся в спину камней",
    "и даже просто трение пальцев,\nрождая искру — стоит больше.",
    "а я вот жызнб живу.\nглупые какие-то вопросы",
    "серая чайка научилась летать\ncеной двух упавших с крыши",
    "потому, что я способен на такое,\nпускай и бесполезное, но всё же добро.",
    "слишком резко открыли малютке\nглаза на болезнь.",
    "бальзак и карельский бальзам,\nницше и полынное винишко",
    "а он давно и не смотрит в озеро\nчтоб своё вдруг лицо в отражении\nзаплаканным не увидеть",
    "и если от него так много пламени,\nзачем над головой держать его, ответь?",
    "ведь со мной не будет \nпоследней буквы алфавита,\nа значит, и этой войны.",
    "ещё один бэнд не доиграл свою музыку,\nи крутится дальше шар.",
    "где бы он ни был — я знаю — там тепло, \nпускай и по-прибойному грустно,\nпо-закатному тихо",
    "почему ты не боишься Кетцалькоатля,\nтанцующего в ночном небе всеми красками",
    "я упал за тобою в мир тысячи слёз\nстрижом или чайкой уставшей",
    "счастье живёт поцелуем меж рёберных арок,\nи умирает с последними искрами ног",
    "ну а кто-то будет помнить всё\nон будет помнить всё",
    "неподъёмен, надуман и пуст!\nбесконечно марселен и пруст!",
    "как туман нас накроет крыльями,\nкак вода всё сотрёт до линии",
    "люби сома за гладкий лоб,\nза то, что он почти коза.",
    "...если он когда-нибудь будет.\nтаково было завещание орфея."
]

# ================= КЛАВИАТУРЫ =================
def get_main_keyboard_2_buttons():
    """🔹 2 кнопки: для новых пользователей"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✨ Воззвать к поэзии", callback_data="invoke_poetry")],
        [InlineKeyboardButton(text="📜 Прочесть завещание Орфея", url=ORPHEUS_CHANNEL)],
    ])
    return keyboard

def get_main_keyboard_3_buttons():
    """🔹 3 кнопки: после первого предсказания"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✨ Воззвать к поэзии", callback_data="invoke_poetry")],
        [InlineKeyboardButton(text="📜 Прочесть завещание Орфея", url=ORPHEUS_CHANNEL)],
        [InlineKeyboardButton(text="🪙 Кинуть монетку в колодец", url=TINKOFF_LINK)],
    ])
    return keyboard

def get_instruction_keyboard():
    """🔹 Инструкция + 2 кнопки"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌙 Послание от музы", callback_data="get_prediction")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_start")],
    ])
    return keyboard

def get_prediction_back_keyboard():
    """🔹 Предсказание + 1 кнопка Назад"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_start")],
    ])
    return keyboard

def get_wait_keyboard():
    """🔹 Таймер активен + кнопка Ждать музу"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌙 Ждать музу", callback_data="wait_muse")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_start")],
    ])
    return keyboard

def get_euterpe_keyboard():
    """🔹 Сообщение об Эвтерпе + кнопка Назад"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_start")],
    ])
    return keyboard

# ================= ХЕНДЛЕРЫ =================
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    user_data = get_user_data(user_id)
    
    print(f"🔵 cmd_start: user_id={user_id}")
    print(f"🔍 user_data={user_data}")
    
    if user_data and user_data[1] == 1:
        print(f"✅ Показываем 3 кнопки (has_received_prediction={user_data[1]})")
        await message.answer(
            "<b>Орфей приветствует тебя. куда в этот раз зовёт тебя сердце?</b>",
            reply_markup=get_main_keyboard_3_buttons(),
            parse_mode="HTML"
        )
    else:
        print(f"❌ Показываем 2 кнопки (user_data={user_data})")
        await message.answer(
            "<b>Орфей приветствует тебя. куда в этот раз зовёт тебя сердце?</b>",
            reply_markup=get_main_keyboard_2_buttons(),
            parse_mode="HTML"
        )

async def handle_any_message(message: types.Message):
    """Обработчик всех текстовых сообщений"""
    await cmd_start(message)

async def invoke_poetry_callback(callback: types.CallbackQuery):
    """📍 Кнопка «Воззвать к поэзии» — проверка таймера ПЕРЕД инструкцией"""
    user_id = callback.from_user.id
    
    # 🔍 ПРОВЕРКА ТАЙМЕРА
    timer_active, time_left = check_timer(user_id)
    
    if timer_active:
        # Таймер активен — показываем ожидание
        await callback.message.answer(
            "🎭 <b>голос музы стих, струны её лиры не столь звонки.</b>\n\n"
            "поэзия звучит в сердце каждого, но она мимолётна, как ветер. "
            "быть может, она откроется вам позже?\n\n"
            f"⏳ <i>осталось: {time_left}</i>",
            reply_markup=get_wait_keyboard(),
            parse_mode="HTML"
        )
        await callback.answer()
        return
    
    # Таймер прошёл — показываем инструкцию
    await callback.message.answer(
        "🌙 <b>созерцатель!</b>\n\n"
        "в сумраке млечного пути опасно блуждать одному. "
        "стоя на перепутье, мудрецы порой обращались к звёздам; "
        "легендарный Орфей же всегда внимал голосу музы.\n\n"
        "поэзия — это всегда хождение через туман, бесконечный поиск. "
        "чего сейчас ищет ваше сердце? задайте музе вопрос, и пусть её речь откроется вам, "
        "как книга оракула. или же ваша душа ищет пристанища от вечных вопросов? "
        "тогда пусть метафоры говорят на вашем языке. ваш путь подобен циклу бабочки: "
        "вы сами вольны выбирать, кем обратиться.\n\n"
        "но помните! нельзя взывать к поэзии слишком часто. "
        "как луна сменяет солнце, так и музы сменяют друг друга в вечном танце красоты. "
        "и лишь раз в 12 часов путник волен войти в этот круг.",
        reply_markup=get_instruction_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

async def get_prediction_callback(callback: types.CallbackQuery):
    """📍 Кнопка «Послание от музы» — выдача предсказания"""
    user_id = callback.from_user.id
    
    # 🔍 ПОВТОРНАЯ ПРОВЕРКА ТАЙМЕРА (защита)
    timer_active, time_left = check_timer(user_id)
    
    if timer_active:
        await callback.message.answer(
            "🎭 <b>голос музы стих, струны её лиры не столь звонки.</b>\n\n"
            "поэзия звучит в сердце каждого, но она мимолётна, как ветер. "
            "быть может, она откроется вам позже?\n\n"
            f"⏳ <i>осталось: {time_left}</i>",
            reply_markup=get_wait_keyboard(),
            parse_mode="HTML"
        )
        await callback.answer()
        return
    
    # ✅ Выдача предсказания + запись времени + включение таймера
    update_user_prediction_time(user_id, datetime.now().isoformat())
    prediction = random.choice(PREDICTIONS)
    
    await callback.message.answer(
        "🌙 <b>муза шепчет:</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>{prediction}</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "✨ <i>сохрани эти строки в сердце.</i>",
        reply_markup=get_prediction_back_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

async def wait_muse_callback(callback: types.CallbackQuery):
    """📍 Кнопка «Ждать музу» — сообщение об Эвтерпе"""
    await callback.message.answer(
        "🕊️ <i>Эвтерпа спустится к вам, когда пробьёт час.</i>",
        reply_markup=get_euterpe_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

async def back_to_start_callback(callback: types.CallbackQuery):
    """📍 Кнопка «Назад» — возврат к приветственному сообщению"""
    await cmd_start(callback.message)
    await callback.answer()

# ================= ФОНОВАЯ ЗАДАЧА (УВЕДОМЛЕНИЯ) =================
async def check_notifications(bot: Bot):
    try:
        users_to_notify = get_users_to_notify()
        for user_id in users_to_notify:
            try:
                await bot.send_message(
                    user_id,
                    "🌟 <b>созерцатель! в хороводе светил взошла твоя звезда.</b>\n\n"
                    "<i>муза внемлет вопросам — послушай, что она хочет тебе сказать...</i>",
                    parse_mode="HTML"
                )
                set_user_notified(user_id)
                logging.info(f"Уведомление отправлено пользователю {user_id}")
            except Exception as e:
                logging.error(f"Не удалось отправить уведомление {user_id}: {e}")
    except Exception as e:
        logging.error(f"Ошибка проверки уведомлений: {e}")

async def notification_scheduler(bot: Bot):
    while True:
        await asyncio.sleep(CHECK_INTERVAL_MINUTES * 60)
        await check_notifications(bot)

# ================= ЗАПУСК =================
async def main():
    init_db()
    fix_database()  # 🔥 Исправление базы данных при запуске
    
    bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher()
    
    dp.message.register(cmd_start, CommandStart())
    dp.message.register(handle_any_message)
    dp.callback_query.register(invoke_poetry_callback, F.data == "invoke_poetry")
    dp.callback_query.register(get_prediction_callback, F.data == "get_prediction")
    dp.callback_query.register(wait_muse_callback, F.data == "wait_muse")
    dp.callback_query.register(back_to_start_callback, F.data == "back_to_start")
    
    # Запуск фоновой задачи уведомлений
    asyncio.create_task(notification_scheduler(bot))
    
    print("🌙 Бот Орфея запущен! Напишите ему в Телеграм.")
    await dp.start_polling(bot)

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("🛑 Бот остановлен")