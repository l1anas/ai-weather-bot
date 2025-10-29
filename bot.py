import os
import logging
from datetime import datetime
from functools import lru_cache
from dotenv import load_dotenv
import requests
import aiohttp
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

load_dotenv()

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

CITY, DAYS, LOCATION_FORECAST, LOCATION_FORECAST_DAYS = range(4)

TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN')
OPENWEATHER_API_KEY = os.getenv('OPENWEATHER_API_KEY')
AI_API_KEY = os.getenv('DEEPSEEK_API_KEY')

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        await update.message.reply_text(
            "Привет! Я бот погоды.\n"
            "Доступные команды:\n"
            "/weather - текущая погода по городу\n"
            "/forecast - прогноз по городу\n"
            "/location_weather - текущая погода по геолокации\n"
            "/location_forecast - прогноз по геолокации"
        )
    except Exception as e:
        logger.error(f"Неожиданная ошибка в start: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")


async def exit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        user = update.effective_user
        await update.message.reply_text(f"Аревуа 👋🏾, {user.first_name}")
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")


async def weather_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        await update.message.reply_text("Введите название города для текущей погоды:")
        return CITY
    except Exception as e:
        logger.error(f"Неожиданная ошибка в weather_command: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")
        return ConversationHandler.END


async def handle_weather_city(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        city = update.message.text
        weather = get_current_weather(city)
        recommendation = await get_outfit_recommendation(weather)
        message = (
            f"🌤 Погода в {city}:\n"
            f"🌡 Температура: {weather['temp']}°C (ощущается как {weather['feels_like']}°C)\n"
            f"📝 {weather['description']}\n"
            f"💧 Влажность: {weather['humidity']}%\n"
            f"🌀 Давление: {weather['pressure']} hPa\n"
            f"🌬 Ветер: {weather['wind_speed']} м/с\n"
            f"👕 Рекомендация по одежде: {recommendation}"
        )
        await update.message.reply_text(message)
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка запроса к API: {e}")
        await update.message.reply_text("Сервис погоды временно недоступен. Попробуйте позже.")
    except ValueError as e:
        logger.error(f"Ошибка обработки данных: {e}")
        await update.message.reply_text("Не удалось обработать данные о погоде.")
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")
    return ConversationHandler.END


async def forecast_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        await update.message.reply_text("Введите город для прогноза погоды:")
        return CITY
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")
        return ConversationHandler.END


async def get_forecast_days(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        context.user_data['city'] = update.message.text
        await update.message.reply_text("На сколько дней показать прогноз? (максимум 5 дней)")
        return DAYS
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")
        return ConversationHandler.END


async def handle_forecast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        days = int(update.message.text)
        if days < 1 or days > 5:
            await update.message.reply_text("Пожалуйста, введите число от 1 до 5 👺")
            return DAYS

        city = context.user_data['city']
        forecast_data = get_weather_forecast(city, days)
        formatted_forecast = await format_forecast_with_outfit(forecast_data, days)  # Добавлен await
        message = f"Прогноз погоды в {city} на {days} дней:\n\n{formatted_forecast}"
        await update.message.reply_text(message)
    except ValueError:
        await update.message.reply_text("Пожалуйста, введите число")
        return DAYS
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка запроса к API: {e}")
        await update.message.reply_text("Сервис погоды временно недоступен. Попробуйте позже.")
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")
    return ConversationHandler.END


async def location_weather_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        await update.message.reply_text(
            "Пожалуйста, отправьте вашу геолокацию (используйте кнопку 'Прикрепить' -> 'Геолокация')"
        )
        return LOCATION_FORECAST
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")
        return ConversationHandler.END


async def handle_location_weather(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        location = update.message.location
        weather = get_weather_by_coords(location.latitude, location.longitude)
        city_name = weather.get('city', 'вашем местоположении')
        recommendation = await get_outfit_recommendation({  # Исправленный вызов
            'temp': weather['temp'],
            'feels_like': weather['feels_like'],
            'description': weather['description'],
            'humidity': weather['humidity'],
            'wind_speed': weather['wind_speed']
        })
        message = (
            f"🌤 Погода в {city_name}:\n"
            f"🌡 Температура: {weather['temp']}°C (ощущается как {weather['feels_like']}°C)\n"
            f"📝 {weather['description']}\n"
            f"💧 Влажность: {weather['humidity']}%\n"
            f"🌀 Давление: {weather['pressure']} hPa\n"
            f"🌬 Ветер: {weather['wind_speed']} м/с\n"
            f"👕 Рекомендация по одежде: {recommendation}"
        )
        await update.message.reply_text(message)
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка запроса к API: {e}")
        await update.message.reply_text("Сервис погоды временно недоступен. Попробуйте позже.")
    except ValueError as e:
        logger.error(f"Ошибка обработки данных: {e}")
        await update.message.reply_text("Не удалось обработать данные о погоде.")
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")
    return ConversationHandler.END


async def location_forecast_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        await update.message.reply_text(
            "Пожалуйста, отправьте вашу геолокацию для прогноза "
            "(используйте кнопку 'Прикрепить' -> 'Геолокация')"
        )
        return LOCATION_FORECAST
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")
        return ConversationHandler.END


async def handle_location_forecast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        if update.message.location:
            context.user_data['lat'] = update.message.location.latitude
            context.user_data['lon'] = update.message.location.longitude
            await update.message.reply_text("На сколько дней показать прогноз? (максимум 5 дней)")
            return LOCATION_FORECAST_DAYS
        await update.message.reply_text("Пожалуйста, отправьте геолокацию")
        return LOCATION_FORECAST
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")
        return ConversationHandler.END


async def handle_location_forecast_days(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        days = int(update.message.text)
        if days < 1 or days > 5:
            await update.message.reply_text("Пожалуйста, введите число от 1 до 5")
            return LOCATION_FORECAST_DAYS

        lat = context.user_data['lat']
        lon = context.user_data['lon']
        weather = get_weather_by_coords(lat, lon)
        city_name = weather.get('city', 'вашем местоположении')

        forecast_data = get_forecast_by_coords(lat, lon, days)
        formatted_forecast = await format_forecast_with_outfit(forecast_data, days)  # Добавлен await
        message = f"Прогноз погоды в {city_name} на {days} дней:\n\n{formatted_forecast}"
        await update.message.reply_text(message)
    except ValueError:
        await update.message.reply_text("Пожалуйста, введите число")
        return LOCATION_FORECAST_DAYS
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка запроса к API: {e}")
        await update.message.reply_text("Сервис погоды временно недоступен. Попробуйте позже.")
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")
    return ConversationHandler.END

@lru_cache(maxsize=100)
def get_current_weather(city: str) -> dict:
    try:
        url = "https://api.openweathermap.org/data/2.5/weather"
        params = {'q': city, 'appid': OPENWEATHER_API_KEY, 'units': 'metric', 'lang': 'ru'}
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        return parse_weather_data(response.json())
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка запроса к API: {e}")
        raise
    except ValueError as e:
        logger.error(f"Ошибка обработки данных: {e}")
        raise
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        raise


@lru_cache(maxsize=100)
def get_weather_by_coords(lat: float, lon: float) -> dict:
    try:
        url = "https://api.openweathermap.org/data/2.5/weather"
        params = {'lat': lat, 'lon': lon, 'appid': OPENWEATHER_API_KEY, 'units': 'metric', 'lang': 'ru'}
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        return parse_weather_data(response.json())
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка запроса к API: {e}")
        raise
    except ValueError as e:
        logger.error(f"Ошибка обработки данных: {e}")
        raise
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        raise


def parse_weather_data(data: dict) -> dict:
    try:
        return {
            'temp': data['main']['temp'],
            'feels_like': data['main']['feels_like'],
            'description': data['weather'][0]['description'].capitalize(),
            'humidity': data['main']['humidity'],
            'pressure': data['main']['pressure'],
            'wind_speed': data['wind']['speed'],
            'city': data.get('name')
        }
    except KeyError as e:
        logger.error(f"Отсутствует ожидаемый ключ в данных погоды: {e}")
        raise ValueError("Неверный формат данных о погоде")
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        raise


def get_weather_forecast(city: str, days: int) -> list:
    try:
        url = "https://api.openweathermap.org/data/2.5/forecast"
        params = {'q': city, 'appid': OPENWEATHER_API_KEY, 'units': 'metric', 'lang': 'ru', 'cnt': days * 8}
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        return response.json()['list']
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка запроса к API: {e}")
        raise
    except ValueError as e:
        logger.error(f"Ошибка обработки данных: {e}")
        raise
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        raise


@lru_cache(maxsize=100)
def get_forecast_by_coords(lat: float, lon: float, days: int) -> list:
    try:
        url = "https://api.openweathermap.org/data/2.5/forecast"
        params = {'lat': lat, 'lon': lon, 'appid': OPENWEATHER_API_KEY, 'units': 'metric', 'lang': 'ru', 'cnt': days * 8}
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        return response.json()['list']
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка запроса к API: {e}")
        raise
    except ValueError as e:
        logger.error(f"Ошибка обработки данных: {e}")
        raise
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        raise

async def get_outfit_recommendation(weather_data: dict) -> str:
    url = "https://api.intelligence.io.solutions/api/v1/chat/completions"
    prompt = (
        f"Дай краткую рекомендацию по одежде на основе следующих погодных условий:\n"
        f"- Температура: {weather_data['temp']}°C\n"
        f"- Ощущается как: {weather_data['feels_like']}°C\n"
        f"- Погодные условия: {weather_data['description']}\n"
        f"- Влажность: {weather_data['humidity']}%\n"
        f"- Ветер: {weather_data['wind_speed']} м/с\n\n"
        "Рекомендация должна быть краткой (3-5 предложений), на русском языке c шутками, "
        "приводи, пожалуйста, конкретные примеры одежды. Учитывай все предоставленные параметры."
    )

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {AI_API_KEY}",
    }

    payload = {
        "model": "meta-llama/Llama-4-Maverick-17B-128E-Instruct-FP8",
        "messages": [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": prompt}
        ]
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, headers=headers, json=payload) as response:
                response.raise_for_status()
                data = await response.json()
                if 'choices' in data and isinstance(data['choices'], list) and data['choices']:
                    raw_text = data['choices'][0]['message']['content']

                    if '</think>\n\n' in raw_text:
                        bot_text = raw_text.split('</think>\n\n')[1]
                    else:
                        bot_text = raw_text

                    return bot_text

                logger.error(f"Неожиданный формат ответа API: {data}")
                return get_fallback_recommendation(weather_data['temp'], weather_data['description'])

    except aiohttp.ClientError as e:
        logger.error(f"Ошибка соединения с API: {e}")
        return get_fallback_recommendation(weather_data['temp'], weather_data['description'])
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        return get_fallback_recommendation(weather_data['temp'], weather_data['description'])

def get_fallback_recommendation(temp: float, description: str) -> str:
    """
    Запасная рекомендация на случай, если DeepSeek API недоступен.
    """
    try:
        if temp < 0:
            return "🧤 Очень холодно, надевай тёплую куртку, шапку и перчатки. DeepSeek API недоступен."
        elif temp < 10:
            return "🧥 Холодно. Носи куртку, возможно шапку. DeepSeek API недоступен."
        elif temp < 20:
            return "👔 Лёгкая куртка подойдёт, может быть ветер. DeepSeek API недоступен."
        elif temp < 30:
            return "👕 Тёплая погода, футболка или рубашка будет в самый раз. DeepSeek API недоступен."
        else:
            return "👙 Очень жарко, надевай лёгкую одежду и не забудь про воду. DeepSeek API недоступен."
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        return "Не могу дать рекомендацию по одежде."

async def format_forecast_with_outfit(forecast_data: list, days: int) -> str:
    try:
        daily_data = {}
        for item in forecast_data:
            date = datetime.fromtimestamp(item['dt']).strftime('%d.%m.%Y')
            if date not in daily_data:
                daily_data[date] = {'temps': [], 'descriptions': [], 'humidities': []}
            daily_data[date]['temps'].append(item['main']['temp'])
            daily_data[date]['descriptions'].append(item['weather'][0]['description'])
            daily_data[date]['humidities'].append(item['main']['humidity'])

        message = ""
        for date, data in list(daily_data.items())[:days]:
            avg_temp = round(sum(data['temps']) / len(data['temps']), 1)
            common_desc = max(set(data['descriptions']), key=data['descriptions'].count)
            avg_humidity = round(sum(data['humidities']) / len(data['humidities']))
            recommendation = await get_outfit_recommendation({
                'temp': avg_temp,
                'feels_like': avg_temp,
                'description': common_desc,
                'humidity': avg_humidity,
                'wind_speed': 0
            })

            message += (
                f"🗓 {date}:\n"
                f"🌡 {avg_temp}°C, {common_desc.capitalize()}\n"
                f"💧 Влажность: {avg_humidity}%\n"
                f"👕 Рекомендация: {recommendation}\n\n"
            )
        return message.strip()
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        return "Не удалось сформировать прогноз."


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        await update.message.reply_text("Операция отменена")
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        await update.message.reply_text("Произошла непредвиденная ошибка.")
        return ConversationHandler.END


def main() -> None:
    try:
        application = Application.builder().token(TELEGRAM_TOKEN).build()

        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("exit", exit))

        application.add_handler(ConversationHandler(
            entry_points=[CommandHandler("weather", weather_command)],
            states={CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_weather_city)]},
            fallbacks=[CommandHandler("cancel", cancel)]
        ))

        application.add_handler(ConversationHandler(
            entry_points=[CommandHandler("forecast", forecast_command)],
            states={
                CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_forecast_days)],
                DAYS: [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_forecast)]
            },
            fallbacks=[CommandHandler("cancel", cancel)]
        ))

        application.add_handler(ConversationHandler(
            entry_points=[CommandHandler("location_weather", location_weather_command)],
            states={LOCATION_FORECAST: [MessageHandler(filters.LOCATION, handle_location_weather)]},
            fallbacks=[CommandHandler("cancel", cancel)]
        ))

        application.add_handler(ConversationHandler(
            entry_points=[CommandHandler("location_forecast", location_forecast_command)],
            states={
                LOCATION_FORECAST: [MessageHandler(filters.LOCATION, handle_location_forecast)],
                LOCATION_FORECAST_DAYS: [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_location_forecast_days)],
            },
            fallbacks=[CommandHandler("cancel", cancel)]
        ))

        application.run_polling()
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)


if __name__ == "__main__":
    main()