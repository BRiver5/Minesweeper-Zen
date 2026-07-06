# Minesweeper Zen — План реализации

> Спокойный минёр без таймера и взрывов. MVP по спецификации `minesweeper_zen_build_spec.md`.

## Архитектура

```
Minesweeper Zen/
├── backend/                  # FastAPI + SQLAlchemy + SQLite
│   ├── app/
│   │   ├── main.py           # приложение, CORS, роутеры
│   │   ├── database.py       # engine, session, Base
│   │   ├── models.py         # Device, Game
│   │   ├── schemas.py        # Pydantic-схемы
│   │   └── routers/
│   │       ├── device.py     # POST /device/register
│   │       └── games.py      # POST /games, GET /games/stats/{uuid}, GET /games/history/{uuid}
│   ├── tests/test_api.py     # интеграционные тесты API
│   └── requirements.txt
└── mobile/                   # Expo SDK 54, React Native + TypeScript
    ├── App.tsx               # навигация + инициализация (device UUID, регистрация)
    └── src/
        ├── theme/            # дзен-палитра, типографика (Nunito)
        ├── game/             # чистый движок: генерация поля, first-click-safe, flood fill, win/loss
        ├── api/              # клиент бэкенда + офлайн-очередь отправки результатов
        ├── storage/          # AsyncStorage: настройки, пауза игры, device UUID, очередь
        ├── context/          # SettingsProvider (стопвотч/хаптика/звук)
        ├── components/       # Cell, Board, CounterPill, ResultModal, чарты (react-native-svg)
        └── screens/          # Home, DifficultySelect, Game, Stats, Settings, HowToPlay
```

## Этапы

### Этап 1 — Бэкенд (FastAPI)
1. Модели SQLAlchemy: `Device(id, device_uuid unique+indexed, created_at)`,
   `Game(id, device_id FK, difficulty enum, result enum, duration_seconds nullable, cells_revealed, mines_flagged_correctly, created_at)`.
2. Эндпоинты:
   - `POST /device/register` — идемпотентная регистрация по UUID.
   - `POST /games` — сохранение завершённой партии.
   - `GET /games/stats/{device_uuid}` — агрегаты: win-rate по сложностям, партии за 30 дней, лучшие времена, тоталы, текущий стрик.
   - `GET /games/history/{device_uuid}` — пагинированная история.
3. Все данные считаются реально из SQLite (никакого мок-JSON).
4. Тесты pytest на все эндпоинты + запуск uvicorn для ручной проверки.

### Этап 2 — Каркас мобильного приложения
1. `create-expo-app` (blank-typescript, SDK 54), установка: react-native-reanimated,
   react-native-gesture-handler, react-native-svg, @react-navigation/native + native-stack,
   expo-application, expo-crypto, expo-haptics, expo-font (+ Nunito), async-storage.
2. Тема: пастельная палитра из спеки (фон `#EDEBE6`, клетки `#D6D9D2`/`#F5F1E8`,
   мягкие цвета цифр 1–8, флажок-коралл, пилюли счётчиков `#3A4750` на кремовом).
3. Навигация с fade+slide переходами (~250мс).

### Этап 3 — Игровой движок (чистый TS, без UI)
1. Типы: `Cell`, `BoardState`, `Difficulty` (easy 9×9/10, medium 16×16/40, hard 30×16/99).
2. Мины размещаются после первого тапа, исключая клетку и её соседей (first-click-safe).
3. Flood fill нулевых клеток с волновым порядком (для каскадной анимации — каждая клетка получает `revealWave`).
4. Флаги, условие победы (открыты все не-мины), поражение (открыта мина), подсчёт корректных флагов.
5. Юнит-тесты движка (jest-expo или node-тесты через tsx).

### Этап 4 — Экраны
1. **Init/Splash**: загрузка/генерация UUID (expo-crypto), тихая регистрация на бэке, загрузка шрифтов.
2. **Home**: лого + слоган, New Game / Continue (если есть пауза) / Stats / Settings / How to Play.
3. **Difficulty Select**: три карточки с размером и числом мин.
4. **Game Board**: пан/зум для Hard (gesture-handler + reanimated), верхняя панель
   (счётчик мин, опциональный секундомер, пауза, режим флага), long-press для флага,
   анимации: каскадное открытие со стаггером, bounce флажка, мягкий пульс мин при
   проигрыше, свечение поля при победе. Модалка результата (время, открытые клетки,
   Play Again / Back to Menu). Автосохранение состояния при сворачивании.
5. **Stats**: стат-карточки (всего игр/побед/стрик) + донат win-rate, бар-чарт игр за
   30 дней, бар-чарт лучших времён — всё на react-native-svg по живым данным бэка;
   дружелюбный empty state.
6. **Settings**: секундомер/хаптика/звук, сброс статистики с подтверждением, версия.
7. **How to Play**: иллюстрированные правила (реальный текст).

### Этап 5 — Данные и офлайн
1. Каждая завершённая партия отправляется на бэкенд; при ошибке сети — в очередь
   AsyncStorage с ретраем при следующем запуске/фокусе Stats.
2. Пауза/резюм: сериализация состояния поля в AsyncStorage.
3. Настройки персистятся локально.

### Этап 6 — Верификация
1. `pytest` бэкенда — все зелёные.
2. `tsc --noEmit` мобильного проекта — без ошибок.
3. Юнит-тесты движка — зелёные.
4. Ручной прогон API через uvicorn + запросы (register → games → stats).

## Ключевые решения
- **Чарты**: собственные компоненты на react-native-svg (донат/бары) с entrance-анимацией
  reanimated — «real charting via react-native-svg», без тяжёлой зависимости victory/skia.
- **Состояние игры**: reducer + чистые функции движка; UI только диспатчит ходы.
- **URL бэкенда**: константа в `src/api/config.ts` (localhost / LAN IP), геймплей полностью
  офлайн-способен.
- **Без логинов, без рекламы, без заглушек** — по спеке.
