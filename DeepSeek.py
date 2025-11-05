import os
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import Application, CommandHandler, MessageHandler, ConversationHandler, filters, CallbackContext
import logging
import httpx

def sanitize_markdown(text):
    """Убирает все Markdown-символы из текста."""
    if not text:
        return "Нет данных"

    # Список символов Markdown, которые мы будем удалять
    markdown_chars = r'_*`~>#+-=|$^\\'

    # Последовательная замена всех Markdown-символов
    for char in markdown_chars:
        text = text.replace(char, '')

    # Также уберём HTML-подобные теги, если они есть
    text = text.replace('<b>', '').replace('</b>', '')
    text = text.replace('<i>', '').replace('</i>', '')
    text = text.replace('<u>', '').replace('</u>', '')
    text = text.replace('<code>', '').replace('</code>', '')
    text = text.replace('<pre>', '').replace('</pre>', '')

    return text.strip()


# --- Настройка логирования ---
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# --- Переменные окружения ---
BOT_TOKEN = "8070943526:AAETSclguvdwXGG1wbRbxwX1ol2albL9U6Q"
DEEPSEEK_API_KEY = "sk-a331500826074dccad83ab679234afeb"

if not BOT_TOKEN:
    logger.error("ERROR: TELEGRAM_BOT_TOKEN не определен.")
    exit(1)

if not DEEPSEEK_API_KEY:
    logger.error("ERROR: DEEPSEEK_API_KEY не определен.")
    exit(1)

# --- Состояния разговора (Conversation States) ---
(
    START_MENU, GENDER, AGE, PROFESSION, BMI, COMPLAINTS, SYMPTOMS_START,
    SYMPTOMS_FREQUENCY, PREVIOUS_SYMPTOMS, CHRONIC_DISEASES, MEDICATIONS,
    BAD_HABITS, CONTACTS, FAMILY_DISEASES, HEREDITARY_DISEASES,
    ADDITIONAL_INFO, LAB_RESULTS, ADD_PREVIOUS_INFO
) = range(18)

# --- Клавиатура с кнопками ---
keyboard = [["Начать", "Добавить информацию о предыдущем пациенте"]]
reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


# --- Глобальный клиент с отключенным таймаутом ---
client = httpx.Client(timeout=None)


# --- Функция для отправки запросов к DeepSeek API ---
def get_deepseek_response(prompt, api_key):
    """Отправляет запрос в DeepSeek API и возвращает ответ."""
    url = "https://api.deepseek.com/v1/chat/completions  "  # Замените на реальный URL API DeepSeek
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    data = {
        "model": "deepseek-chat",  # Укажите имя модели DeepSeek
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.7,
    }

    try:
        client = httpx.Client(timeout=None)
        response = client.post(url, json=data, headers=headers)
        response.raise_for_status()  # Проверяем статус ответа
        return response.json()["choices"][0]["message"]["content"].strip()
    except httpx.HTTPStatusError as e:
        logger.error(f"DeepSeek API error: {e.response.status_code} - {e.response.text}")
        return "Извините, произошла ошибка при обращении к DeepSeek API. Пожалуйста, попробуйте позже."
    except Exception as e:
        logger.error(f"An unexpected error occurred: {e}")
        return "Извините, произошла непредвиденная ошибка. Пожалуйста, попробуйте позже."



# --- Обработчики команд и сообщений ---
async def start_menu(update: Update, context: CallbackContext):
    """Показывает главное меню при любом текстовом сообщении."""
    await update.message.reply_text("Выберите действие:", reply_markup=reply_markup)
    return START_MENU

async def start(update: Update, context: CallbackContext):
    """Показывает главное меню при команде /start"""
    await update.message.reply_text("Выберите действие:", reply_markup=reply_markup)
    return START_MENU

async def handle_start_message(update: Update, context: CallbackContext):
    """Обрабатывает текстовое сообщение 'Начать' как команду /start"""
    await update.message.reply_text("Выберите действие:", reply_markup=reply_markup)
    return START_MENU


async def begin_conversation(update: Update, context: CallbackContext):
    """Начинает диалог и задает первый вопрос."""
    await update.message.reply_text(
        "Здравствуйте! Я медицинский бот. Пожалуйста, ответьте на мои вопросы, чтобы я мог помочь вам.",
        reply_markup=ReplyKeyboardRemove()
    )
    await update.message.reply_text("Укажите пол пациента (Мужской/Женский)?")
    return GENDER


async def add_previous_info(update: Update, context: CallbackContext):
    """Запрашивает дополнительную информацию к уже собранным данным пациента."""
    if not context.user_data:
        await update.message.reply_text("Нет данных о предыдущем пациенте. Начните новый диалог.", reply_markup=reply_markup)
        return ConversationHandler.END

    await update.message.reply_text(
        "Введите дополнительную информацию о предыдущем пациенте:",
        reply_markup=ReplyKeyboardRemove()
    )
    return ADD_PREVIOUS_INFO

async def handle_additional_info(update: Update, context: CallbackContext):
    """Обрабатывает дополнительную информацию и отправляет обновлённый промпт в DeepSeek."""
    additional_info = update.message.text
    context.user_data['additional_info'] = context.user_data.get('additional_info', '') + " " + additional_info

    await update.message.reply_text("🕒 Ваш запрос обрабатывается...")

    # Формируем новый промпт
    prompt = (
        f"На основе следующей медицинской информации о пациенте, пожалуйста, дайте предположительный диагноз с указанием кода по МКБ 10, план лечения с указанием названий и дозировок, а также план обследования для уточнения диагноза\n"
        f"Пол: {context.user_data.get('gender', 'Не указано')}\n"
        f"Возраст: {context.user_data.get('age', 'Не указано')}\n"
        f"Профессия: {context.user_data.get('profession', 'Не указано')}\n"
        f"Рост и вес: {context.user_data.get('bmi', 'Не указано')}\n"
        f"Основные жалобы: {context.user_data.get('complaints', 'Не указано')}\n"
        f"Когда начались симптомы: {context.user_data.get('symptoms_start', 'Не указано')}\n"
        f"Как часто проявляются симптомы: {context.user_data.get('symptoms_frequency', 'Не указано')}\n"
        f"Были ли ранее подобные симптомы: {context.user_data.get('previous_symptoms', 'Не указано')}\n"
        f"Хронические заболевания: {context.user_data.get('chronic_diseases', 'Не указано')}\n"
        f"Принимаемые лекарства: {context.user_data.get('medications', 'Не указано')}\n"
        f"Вредные привычки: {context.user_data.get('bad_habits', 'Не указано')}\n"
        f"Контакты с больными: {context.user_data.get('contacts', 'Не указано')}\n"
        f"Семейные заболевания: {context.user_data.get('family_diseases', 'Не указано')}\n"
        f"Наследственные заболевания: {context.user_data.get('hereditary_diseases', 'Не указано')}\n"
        f"Дополнительные сведения: {context.user_data.get('additional_info', 'Не указано')}\n"
        f"Результаты исследований: {context.user_data.get('lab_results', 'Не указано')}\n"
        f"Ответ должен быть кратким и информативным."
    )

    raw_response = get_deepseek_response(prompt, DEEPSEEK_API_KEY)
    clean_response = sanitize_markdown(raw_response)

    await update.message.reply_text(clean_response, reply_markup=reply_markup)

    return START_MENU

async def gender(update: Update, context: CallbackContext):
    """Обрабатывает пол пациента и задает следующий вопрос."""
    gender = update.message.text.lower()
    if gender in ("мужской", "женский", "м", "ж"):
        context.user_data['gender'] = gender
        await update.message.reply_text("Укажите возраст пациента (число)?")
        return AGE
    else:
        await update.message.reply_text("Пожалуйста, укажите пол пациента (Мужской/Женский).")
        return GENDER

async def age(update: Update, context: CallbackContext):
    """Обрабатывает возраст пациента и задает следующий вопрос."""
    try:
        age = int(update.message.text)
        if 0 <= age <= 150:  # Добавлена проверка возраста
            context.user_data['age'] = age
            await update.message.reply_text("Укажите профессию пациента?")
            return PROFESSION
        else:
            await update.message.reply_text("Пожалуйста, введите корректный возраст (от 0 до 150 лет).")
            return AGE
    except ValueError:
        await update.message.reply_text("Пожалуйста, введите возраст в виде числа.")
        return AGE

async def profession(update: Update, context: CallbackContext):
    """Обрабатывает профессию пациента и задает следующий вопрос."""
    context.user_data['profession'] = update.message.text
    await update.message.reply_text("Укажите рост и массу тела пациента (например, 175 см, 70 кг)?")
    return BMI

async def bmi(update: Update, context: CallbackContext):
    """Обрабатывает рост и массу тела и задает следующий вопрос."""
    context.user_data['bmi'] = update.message.text
    await update.message.reply_text("Основные жалобы пациента?")
    return COMPLAINTS

async def complaints(update: Update, context: CallbackContext):
    """Обрабатывает основные жалобы и задает следующий вопрос."""
    context.user_data['complaints'] = update.message.text
    await update.message.reply_text("Когда начались симптомы?")
    return SYMPTOMS_START

async def symptoms_start(update: Update, context: CallbackContext):
    """Обрабатывает начало симптомов и задает следующий вопрос."""
    context.user_data['symptoms_start'] = update.message.text
    await update.message.reply_text("Как часто и в какое время суток проявляются симптомы?")
    return SYMPTOMS_FREQUENCY

async def symptoms_frequency(update: Update, context: CallbackContext):
    """Обрабатывает частоту симптомов и задает следующий вопрос."""
    context.user_data['symptoms_frequency'] = update.message.text
    await update.message.reply_text("Были ли у пациента ранее подобные симптомы?")
    return PREVIOUS_SYMPTOMS

async def previous_symptoms(update: Update, context: CallbackContext):
    """Обрабатывает наличие предыдущих симптомов и задает следующий вопрос."""
    context.user_data['previous_symptoms'] = update.message.text
    await update.message.reply_text("Есть ли у пациента хронические заболевания?")
    return CHRONIC_DISEASES

async def chronic_diseases(update: Update, context: CallbackContext):
    """Обрабатывает наличие хронических заболеваний и задает следующий вопрос."""
    context.user_data['chronic_diseases'] = update.message.text
    await update.message.reply_text("Принимал ли пациент какие-либо лекарства или проводил лечение?")
    return MEDICATIONS

async def medications(update: Update, context: CallbackContext):
    """Обрабатывает принимаемые лекарства и проводимое лечение и задает следующий вопрос."""
    context.user_data['medications'] = update.message.text
    await update.message.reply_text("Есть ли у пациента вредные привычки?")
    return BAD_HABITS

async def bad_habits(update: Update, context: CallbackContext):
    """Обрабатывает наличие вредных привычек и задает следующий вопрос."""
    context.user_data['bad_habits'] = update.message.text
    await update.message.reply_text("Были ли у пациента контакты с больными людьми?")
    return CONTACTS

async def contacts(update: Update, context: CallbackContext):
    """Обрабатывает наличие контактов с больными и задает следующий вопрос."""
    context.user_data['contacts'] = update.message.text
    await update.message.reply_text("Есть ли у кого-то из родственников пациента подобные заболевания?")
    return FAMILY_DISEASES

async def family_diseases(update: Update, context: CallbackContext):
    """Обрабатывает наличие семейных заболеваний и задает следующий вопрос."""
    context.user_data['family_diseases'] = update.message.text
    await update.message.reply_text("Были ли в семье пациента случаи наследственных заболеваний?")
    return HEREDITARY_DISEASES

async def hereditary_diseases(update: Update, context: CallbackContext):
    """Обрабатывает наличие наследственных заболеваний и задает следующий вопрос."""
    context.user_data['hereditary_diseases'] = update.message.text
    await update.message.reply_text("Дополнительные сведения (отклонения от нормы при проведении физикальных методов исследования или иная информация)?")
    return ADDITIONAL_INFO

async def additional_info(update: Update, context: CallbackContext):
    """Обрабатывает дополнительные сведения и задает следующий вопрос."""
    context.user_data['additional_info'] = update.message.text
    await update.message.reply_text("Укажите результаты лабораторных и инструментальных исследований.")
    return LAB_RESULTS

async def lab_results(update: Update, context: CallbackContext):
    """Обрабатывает результаты лабораторных исследований и генерирует диагноз."""
    context.user_data['lab_results'] = update.message.text

    await update.message.reply_text("🕒 Ваш запрос обрабатывается...")

    # Формируем запрос для DeepSeek
    prompt = (
        f"На основе следующей медицинской информации о пациенте, пожалуйста, дайте предположительный диагноз с указанием кода по МКБ 10, план лечения с указанием названий и дозировок, а также план обследования для уточнения диагноза\n"
        f"Пол: {context.user_data.get('gender', 'Не указано')}\n"
        f"Возраст: {context.user_data.get('age', 'Не указано')}\n"
        f"Профессия: {context.user_data.get('profession', 'Не указано')}\n"
        f"Рост и вес: {context.user_data.get('bmi', 'Не указано')}\n"
        f"Основные жалобы: {context.user_data.get('complaints', 'Не указано')}\n"
        f"Когда начались симптомы: {context.user_data.get('symptoms_start', 'Не указано')}\n"
        f"Как часто проявляются симптомы: {context.user_data.get('symptoms_frequency', 'Не указано')}\n"
        f"Были ли ранее подобные симптомы: {context.user_data.get('previous_symptoms', 'Не указано')}\n"
        f"Хронические заболевания: {context.user_data.get('chronic_diseases', 'Не указано')}\n"
        f"Принимаемые лекарства: {context.user_data.get('medications', 'Не указано')}\n"
        f"Вредные привычки: {context.user_data.get('bad_habits', 'Не указано')}\n"
        f"Контакты с больными: {context.user_data.get('contacts', 'Не указано')}\n"
        f"Семейные заболевания: {context.user_data.get('family_diseases', 'Не указано')}\n"
        f"Наследственные заболевания: {context.user_data.get('hereditary_diseases', 'Не указано')}\n"
        f"Дополнительные сведения: {context.user_data.get('additional_info', 'Не указано')}\n"
        f"Результаты исследований: {context.user_data.get('lab_results', 'Не указано')}\n"
        f"Ответ должен быть кратким и информативным."
    )

    raw_response = get_deepseek_response(prompt, DEEPSEEK_API_KEY)
    clean_response = sanitize_markdown(raw_response)

    await update.message.reply_text(clean_response, reply_markup=reply_markup)

    return START_MENU  # Завершаем диалог

async def cancel(update: Update, context: CallbackContext):
    """Завершает диалог."""
    await update.message.reply_text('Диалог завершен.', reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END

def main():
    application = Application.builder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler('start', start),
            MessageHandler(filters.Regex("^начать$") & filters.TEXT & ~filters.COMMAND, handle_start_message),
        ],
        states={
            START_MENU: [
                MessageHandler(filters.Regex("^Начать$"), begin_conversation),
                MessageHandler(filters.Regex("^Добавить информацию о предыдущем пациенте$"), add_previous_info),
            ],
            GENDER: [MessageHandler(filters.TEXT & ~filters.COMMAND, gender)],
            AGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, age)],
            PROFESSION: [MessageHandler(filters.TEXT & ~filters.COMMAND, profession)],
            BMI: [MessageHandler(filters.TEXT & ~filters.COMMAND, bmi)],
            COMPLAINTS: [MessageHandler(filters.TEXT & ~filters.COMMAND, complaints)],
            SYMPTOMS_START: [MessageHandler(filters.TEXT & ~filters.COMMAND, symptoms_start)],
            SYMPTOMS_FREQUENCY: [MessageHandler(filters.TEXT & ~filters.COMMAND, symptoms_frequency)],
            PREVIOUS_SYMPTOMS: [MessageHandler(filters.TEXT & ~filters.COMMAND, previous_symptoms)],
            CHRONIC_DISEASES: [MessageHandler(filters.TEXT & ~filters.COMMAND, chronic_diseases)],
            MEDICATIONS: [MessageHandler(filters.TEXT & ~filters.COMMAND, medications)],
            BAD_HABITS: [MessageHandler(filters.TEXT & ~filters.COMMAND, bad_habits)],
            CONTACTS: [MessageHandler(filters.TEXT & ~filters.COMMAND, contacts)],
            FAMILY_DISEASES: [MessageHandler(filters.TEXT & ~filters.COMMAND, family_diseases)],
            HEREDITARY_DISEASES: [MessageHandler(filters.TEXT & ~filters.COMMAND, hereditary_diseases)],
            ADDITIONAL_INFO: [MessageHandler(filters.TEXT & ~filters.COMMAND, additional_info)],
            LAB_RESULTS: [MessageHandler(filters.TEXT & ~filters.COMMAND, lab_results)],
            ADD_PREVIOUS_INFO: [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_additional_info)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
        allow_reentry=True,
    )

    application.add_handler(conv_handler)

    async def error(update: Update, context: CallbackContext):
        logger.warning('Update "%s" caused error "%s"', update, context.error)

    application.add_error_handler(error)
    application.run_polling()


if __name__ == '__main__':
    main()