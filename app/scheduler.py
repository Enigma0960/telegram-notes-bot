# Originally written by Enigma0960 (https://gist.github.com/Enigma0960/0afb83db7e597ab2d67b9781d30fe655)

from __future__ import annotations

import heapq
import random
import asyncio
import logging
import itertools

from dataclasses import dataclass, field
from datetime import datetime, timedelta, time
from typing import Awaitable, Callable, Coroutine, Optional, Sequence, Tuple, Any

_LOGGER = logging.getLogger(__name__)


def _now() -> datetime:
    """
    Текущее локальное «осознанное» время.

    :return: ``datetime.datetime`` с установленным ``tzinfo`` (локальная TZ).
    """
    return datetime.now()


def _combine_date_time(base: datetime, t: time) -> datetime:
    """
    Объединить дату ``base`` с временем ``t``, корректно учитывая тайм-зоны.

    :param base: Базовая дата (обычно «сейчас»), c ``tzinfo``.
    :param t: Время суток; если у времени есть ``tzinfo`` и оно отличается, будет приведено к TZ ``base``.
    :return: Новый ``datetime.datetime`` в TZ ``base``.
    """
    tz = base.tzinfo
    if t.tzinfo is not None and tz is not None and t.tzinfo != tz:
        t = t.replace(tzinfo=tz)
    return base.replace(hour=t.hour, minute=t.minute, second=t.second, microsecond=t.microsecond)


def _clip_day(year: int, month: int, day: int) -> int:
    """
    «Срезать» день месяца до максимально доступного для данной пары (год, месяц).

    :param year: Год.
    :param month: Месяц (1..12).
    :param day: Желаемый день (1..31).
    :return: Реально существующий день для (year, month).
    """
    from calendar import monthrange
    return min(day, monthrange(year, month)[1])


class Trigger:
    """
    Базовый интерфейс триггера расписания.

    Класс-наследник обязан реализовать метод ``next(after)``.
    """

    def next(self, after: datetime) -> Optional[datetime]:
        """
        Вернуть следующий момент запуска **строго ПОСЛЕ** ``after``.

        :param after: Точка отсчёта времени (обычно «сейчас»), с ``tzinfo``.
        :return: Следующий момент времени запуска или ``None``, если запусков больше не будет.
        """
        raise NotImplementedError


@dataclass
class DateTrigger(Trigger):
    """
    Однократный запуск задачи в заданный момент времени.

    Используется, если нужно запланировать задачу один раз —
    в конкретную дату и время. После выполнения
    этот триггер больше не возвращает будущих запусков.

    :ivar when: Момент времени (``datetime.datetime``),
                 когда должна выполниться задача.
                 Значение должно быть с тайм-зоной (``tzinfo``),
                 иначе время интерпретируется как локальное.

    Пример
    -------

    Запуск задачи один раз через 5 секунд от текущего момента::

        from datetime import datetime, timedelta
        from scheduler import DateTrigger, Job, AsyncScheduler

        async def my_task():
            print("Выполнилось один раз!")

        trigger = DateTrigger(
            when=datetime.now() + timedelta(seconds=5)
        )

        job = Job(
            id="one_shot",
            func=my_task,
            trigger=trigger
        )

        scheduler = AsyncScheduler()
        scheduler.add_job(job)

    В этом примере задача будет выполнена один раз,
    через 5 секунд после запуска планировщика.
    """

    when: datetime

    def next(self, after: datetime) -> Optional[datetime]:
        if self.when > after:
            return self.when
        return None


@dataclass
class IntervalTrigger(Trigger):
    """
    Планировщик по интервалу.

    Интервалы могут работать в двух режимах:

    * **fixed-rate** — запускает задачу по «идеальной сетке времени»,
      независимо от того, сколько времени заняло выполнение.
      Если задача выполнялась дольше интервала, несколько запусков могут накопиться.
      При включённом ``coalesce=True`` такие пропуски схлопываются до ближайшего запуска.
    * **fixed-delay** — следующий запуск откладывается относительно времени
      окончания предыдущего. Используется, если важно «отдыхать» после работы.

    :ivar every: Интервал между запусками.
                  Задаётся как ``datetime.timedelta``.
    :ivar fixed_rate: Режим планирования:
                       ``True`` — fixed-rate (по расписанию),
                       ``False`` — fixed-delay (от окончания).
    :ivar start_at: Необязательная начальная точка отсчёта.
                     Если указана, то первый запуск будет синхронизирован с этой датой/временем,
                     а последующие будут идти с шагом ``every`` от неё.
    :ivar _last_scheduled: (служебное) Последняя «идеальная» точка запуска.
                           Используется для вычисления следующего момента.
                           Заполняется автоматически при работе планировщика.

    Пример
    -------

    Создание задачи, запускающей функцию каждые 10 секунд, начиная с ближайшей «ровной минуты»::

        from datetime import datetime, timedelta
        from scheduler import IntervalTrigger, Job, AsyncScheduler

        async def my_task():
            print("Выполнение задачи")

        # ближайшая "ровная" минута
        start = datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=1)

        trigger = IntervalTrigger(
            every=timedelta(seconds=10),
            fixed_rate=True,
            start_at=start
        )

        job = Job(
            id="periodic",
            func=my_task,
            trigger=trigger
        )

        scheduler = AsyncScheduler()
        scheduler.add_job(job)

    В этом примере задача начнёт выполняться ровно в заданное время
    и будет запускаться каждые 10 секунд по часам.
    """

    every: timedelta
    fixed_rate: bool = True
    start_at: Optional[datetime] = None

    _last_scheduled: Optional[datetime] = field(default=None, init=False, repr=False)

    def next(self, after: datetime) -> Optional[datetime]:
        if self.start_at and self._last_scheduled is None:
            first = self.start_at
            if first > after:
                self._last_scheduled = first
                return first
            delta = after - first
            steps = int(delta.total_seconds() // self.every.total_seconds()) + 1
            nxt = first + self.every * steps
            self._last_scheduled = nxt
            return nxt

        if self._last_scheduled is None:
            base = after
            nxt = base + self.every
            self._last_scheduled = nxt
            return nxt

        nxt = self._last_scheduled + self.every
        self._last_scheduled = nxt
        return nxt

    def notify_finished(self, finished_at: datetime) -> None:
        if not self.fixed_rate:
            self._last_scheduled = finished_at


@dataclass
class DailyTrigger(Trigger):
    """
    Запуск задачи ежедневно (или каждые *N* дней) в заданное локальное время суток.

    Этот триггер используется, если нужно выполнять задачу каждый день
    (например, в 9:00 утра), либо реже — с шагом в несколько дней.
    Расчёт следующего запуска идёт от текущего момента времени или от
    явно заданной точки ``start_from``.

    :ivar at: Время суток (``datetime.time``), когда должна выполняться задача.
               Может быть без тайм-зоны (интерпретируется в локальном времени)
               или с заданной ``tzinfo``.
    :ivar every_days: Через сколько дней повторять задачу.
                       Значение по умолчанию — ``1`` (каждый день).
    :ivar start_from: Необязательная точка отсчёта (``datetime.datetime``).
                       Если указана, то триггер будет выравнивать запуски
                       относительно неё. Например, если задать ``every_days=2``
                       и ``start_from`` сегодня, то задача будет выполняться
                       через день в указанное время.

    Пример
    -------

    Запуск задачи каждый день в 23:15::

        from datetime import time
        from scheduler import DailyTrigger, Job, AsyncScheduler

        async def backup():
            print("Ежедневное резервное копирование")

        trigger = DailyTrigger(
            at=time(23, 15),
            every_days=1
        )

        job = Job(
            id="daily_backup",
            func=backup,
            trigger=trigger
        )

        scheduler = AsyncScheduler()
        scheduler.add_job(job)

    Пример с шагом в 2 дня (только через день), начиная с сегодняшней даты::

        from datetime import datetime, time, timedelta

        trigger = DailyTrigger(
            at=time(10, 0),
            every_days=2,
            start_from=datetime.now()
        )
    """

    at: time
    every_days: int = 1
    start_from: Optional[datetime] = None

    def next(self, after: datetime) -> Optional[datetime]:
        base = self.start_from or after
        candidate = _combine_date_time(base, self.at)
        if candidate <= after:
            candidate = candidate + timedelta(days=1)
        if self.start_from:
            delta_days = (candidate.date() - self.start_from.date()).days
            mod = delta_days % self.every_days
            if mod != 0:
                candidate += timedelta(days=(self.every_days - mod))
        return candidate


@dataclass
class WeeklyTrigger(Trigger):
    """
    Запуск задачи еженедельно по выбранным дням недели, в заданное время суток.

    Поддерживает шаг по неделям (например, "каждые 2 недели") и список
    нескольких дней недели (например, "по вторникам и пятницам").
    Опорная точка ``anchor_monday`` задаёт начало отсчёта недель,
    если нужно жёсткое выравнивание расписания.

    :ivar weekdays: Последовательность чисел от 0 до 6,
                     где ``0 = понедельник``, ``6 = воскресенье``.
                     Определяет, в какие дни недели будет выполняться задача.
    :ivar at: Время суток (``datetime.time``), когда запускать задачу.
    :ivar every_weeks: Шаг по неделям. По умолчанию ``1`` (каждую неделю).
                        Если указать ``2``, то задача будет выполняться
                        только в каждую вторую неделю.
    :ivar anchor_monday: Необязательная опорная точка (``datetime.datetime``).
                          Используется для вычисления "кратности недель".
                          Обычно это понедельник какой-то недели.
                          Если не задано — берётся текущая неделя относительно ``after``.

    Пример
    -------

    Запуск задачи каждую неделю по понедельникам и четвергам в 9:30 утра::

        from datetime import time
        from scheduler import WeeklyTrigger, Job, AsyncScheduler

        async def report():
            print("Еженедельный отчёт")

        trigger = WeeklyTrigger(
            weekdays=[0, 3],  # понедельник и четверг
            at=time(9, 30),
            every_weeks=1
        )

        job = Job(
            id="weekly_report",
            func=report,
            trigger=trigger
        )

        scheduler = AsyncScheduler()
        scheduler.add_job(job)

    Пример с шагом: каждые 2 недели по вторникам и пятницам в 10:30,
    начиная отсчёт от понедельника 2025-01-06::

        from datetime import datetime, time

        trigger = WeeklyTrigger(
            weekdays=[1, 4],  # вторник и пятница
            at=time(10, 30),
            every_weeks=2,
            anchor_monday=datetime(2025, 1, 6, tzinfo=None)  # понедельник
        )
    """

    weekdays: Sequence[int]
    at: time
    every_weeks: int = 1
    anchor_monday: Optional[datetime] = None

    def next(self, after: datetime) -> Optional[datetime]:
        if not self.weekdays:
            return None

        weekly_days = sorted(set(int(w) % 7 for w in self.weekdays))

        if self.anchor_monday is None:
            weekday = after.weekday()
            anchor = (after - timedelta(days=weekday)).replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            am = self.anchor_monday
            anchor = am.replace(hour=0, minute=0, second=0, microsecond=0)

        weeks_passed = int((after - anchor).days // 7)

        def week_is_valid(w: int) -> bool:
            return (w % self.every_weeks) == 0

        for w in range(weeks_passed, weeks_passed + 104):  # до 2 лет вперёд — точно найдём
            if not week_is_valid(w):
                continue
            week_start = anchor + timedelta(weeks=w)
            for wd in weekly_days:
                candidate = week_start + timedelta(days=wd)
                candidate = candidate.replace(
                    hour=self.at.hour, minute=self.at.minute, second=self.at.second, microsecond=self.at.microsecond
                )
                if candidate > after:
                    return candidate
        return None


@dataclass
class MonthlyDayTrigger(Trigger):
    """
    Запуск задачи ежемесячно (или каждые *N* месяцев) в заданный день месяца и время суток.

    Если выбранный день месяца отсутствует (например, 31-е число в феврале),
    триггер автоматически «срезает» дату до последнего дня месяца
    (28 или 29 для февраля, 30 для апреля, июня, сентября и ноября).

    :ivar day: День месяца (от 1 до 31). Если в текущем месяце такого дня нет,
                будет использован последний доступный день.
    :ivar at: Время суток (``datetime.time``), когда запускать задачу.
    :ivar every_months: Периодичность в месяцах. По умолчанию ``1`` (каждый месяц).
                         Если указать ``2`` — запуск будет происходить раз в два месяца.
    :ivar anchor: Необязательная точка отсчёта (``datetime.datetime``).
                   Используется для вычисления кратности месяцев.
                   Если не задано, берётся текущая дата.

    Пример
    -------

    Запуск задачи 15-го числа каждого месяца в 9:00 утра::

        from datetime import time
        from scheduler import MonthlyDayTrigger, Job, AsyncScheduler

        async def billing():
            print("Формирование ежемесячного счёта")

        trigger = MonthlyDayTrigger(
            day=15,
            at=time(9, 0),
            every_months=1
        )

        job = Job(
            id="monthly_billing",
            func=billing,
            trigger=trigger
        )

        scheduler = AsyncScheduler()
        scheduler.add_job(job)

    Пример с шагом: каждый третий месяц 31-го числа в 12:00.
    Для месяцев короче 31 дня запуск будет перенесён на их последний день::

        from datetime import time

        trigger = MonthlyDayTrigger(
            day=31,
            at=time(12, 0),
            every_months=3
        )
    """

    day: int
    at: time
    every_months: int = 1
    anchor: Optional[datetime] = None  # точка отсчёта «месяцев»

    def next(self, after: datetime) -> Optional[datetime]:
        if self.day < 1 or self.day > 31:
            raise ValueError("day must be in 1..31")

        base = self.anchor or after
        y, m = after.year, after.month

        for i in range(0, 120):
            months_passed = (y - base.year) * 12 + (m - base.month)
            if months_passed % self.every_months == 0:
                d = _clip_day(y, m, self.day)
                candidate = datetime(y, m, d, self.at.hour, self.at.minute, self.at.second, self.at.microsecond,
                                     tzinfo=after.tzinfo)
                if candidate > after:
                    return candidate
            m += 1
            if m > 12:
                y += 1
                m = 1
        return None


@dataclass
class RetryPolicy:
    """
    Политика повторных попыток выполнения задачи (retry).

    Если при выполнении задачи возникает исключение,
    планировщик проверяет настройки ``RetryPolicy`` и может
    перезапустить задачу несколько раз с задержкой.

    :ivar attempts: Максимальное количество повторных попыток.
                     ``0`` — повторы отключены (по умолчанию).
                     Например, ``3`` означает: 1 основной запуск + до 3 повторов.
    :ivar initial_delay: Начальная задержка перед первым повтором (в секундах).
                          Может быть дробным значением (``1.5`` = 1.5 секунды).
    :ivar multiplier: Множитель экспоненциального роста задержки.
                       Каждый следующий повтор увеличивает задержку в ``multiplier`` раз.
                       Например: при ``initial_delay=2`` и ``multiplier=2``
                       задержки будут: 2с, 4с, 8с, 16с…
    :ivar max_delay: Максимальная задержка между попытками (секунды).
                      Если расчётное значение превысит этот предел,
                      используется ``max_delay``.
    :ivar retry_exceptions: Кортеж типов исключений, при которых нужно делать ретрай.
                             По умолчанию ``(Exception,)`` — повторять на все ошибки.
                             Можно ограничить, например: ``(TimeoutError, ConnectionError)``.

    Методы
    -------
    ``next_delay(attempt_index)`` — вычисляет задержку для повтора
    с учётом экспоненты и ограничения ``max_delay``.

    Пример
    -------

    Повторить до 3 раз при ``TimeoutError``, начиная с задержки 1 секунда
    и удваивая её, но не более 10 секунд::

        from scheduler import RetryPolicy

        retry = RetryPolicy(
            attempts=3,
            initial_delay=1.0,
            multiplier=2.0,
            max_delay=10.0,
            retry_exceptions=(TimeoutError,)
        )

        # задержки будут: 1с, 2с, 4с
        print([retry.next_delay(i) for i in range(retry.attempts)])
        # [1.0, 2.0, 4.0]

    Использование внутри задачи::

        job = Job(
            id="unstable",
            func=my_unstable_function,
            trigger=IntervalTrigger(timedelta(seconds=5)),
            retry=retry
        )
    """

    attempts: int = 0
    initial_delay: float = 0.0
    multiplier: float = 2.0
    max_delay: float = 60.0
    retry_exceptions: Tuple[type, ...] = (Exception,)

    def next_delay(self, attempt_index: int) -> float:
        d = self.initial_delay * (self.multiplier ** attempt_index)
        return min(d, self.max_delay)


RunFunc = Callable[..., Any]


@dataclass
class Job:
    """
    Описание задачи для асинхронного планировщика.

    Экземпляр ``Job`` связывает вызываемую функцию с триггером расписания,
    а также задаёт политику повторов, поведение при пропусках и ограничения
    по числу запусков.

    :ivar id: Уникальный идентификатор задачи (строка).
               Используется для поиска, отмены и управления задачей.
    :ivar func: Вызываемая функция (обычная или ``async``).
                 Если функция синхронная будет выполнена через ``asyncio.to_thread``.
    :ivar args: Позиционные аргументы, передаваемые в ``func``.
    :ivar kwargs: Именованные аргументы, передаваемые в ``func``.
    :ivar trigger: Экземпляр класса-наследника ``Trigger``
                    (например, ``IntervalTrigger``, ``DateTrigger``).
    :ivar max_runs: Максимальное число запусков.
                     Если ``None`` — ограничений нет.
    :ivar coalesce: Схлопывание пропущенных запусков.
                     Если ``True``, при пропуске нескольких интервалов
                     задача выполнится только один раз в ближайшее будущее.
                     Если ``False`` — каждый пропущенный запуск будет отработан
                     (может вызвать "шторм" задач).
    :ivar misfire_grace: Допустимое опоздание в секундах.
                          Если момент запуска был пропущен больше чем на это время,
                          запуск считается просроченным и пропускается.
    :ivar jitter: Максимальное случайное смещение (в секундах),
                   добавляемое к вычисленному времени запуска.
                   Помогает уменьшить нагрузку при одновременном старте многих задач.
    :ivar retry: Политика повторов (``RetryPolicy``).
                  Определяет, сколько раз и с какими задержками перезапускать
                  задачу при исключении.
    :ivar fixed_delay: Режим для ``IntervalTrigger``.
                        Если ``True``, следующий запуск будет отсчитываться
                        от конца выполнения (fixed-delay).
                        Если ``False`` (по умолчанию) — от расписания (fixed-rate).

    Атрибуты состояния
    -------------------
    :ivar last_run_started: Момент начала последнего запуска (`datetime.datetime`).
    :ivar last_run_finished: Момент окончания последнего запуска (`datetime.datetime`).
    :ivar _run_count: Счётчик выполнений (служебное поле).
    :ivar _cancelled: Флаг отмены задачи.
    :ivar _call: Внутренний метод-обёртка, который вызывает ``func``
                 и обрабатывает как ``async``, так и синхронные функции.

    Пример
    -------

    Создание задачи, которая печатает сообщение каждые 10 секунд,
    с максимальным числом запусков = 5 и джиттером ±0.5 сек::

        from datetime import timedelta
        from scheduler import IntervalTrigger, Job, AsyncScheduler

        async def hello(name: str):
            print("Привет,", name)

        trigger = IntervalTrigger(every=timedelta(seconds=10))

        job = Job(
            id="greeting",
            func=hello,
            args=("Мир",),
            trigger=trigger,
            max_runs=5,
            jitter=0.5
        )

        scheduler = AsyncScheduler()
        scheduler.add_job(job)
    """

    id: str
    func: RunFunc
    args: Tuple[Any, ...] = field(default_factory=tuple)
    kwargs: dict = field(default_factory=dict)
    trigger: Trigger = field(default_factory=lambda: IntervalTrigger(timedelta(seconds=60)))
    max_runs: Optional[int] = None
    coalesce: bool = True
    misfire_grace: float = 60.0
    jitter: float = 0.0
    retry: RetryPolicy = field(default_factory=RetryPolicy)
    fixed_delay: bool = False
    _run_count: int = field(default=0, init=False, repr=False)
    _cancelled: bool = field(default=False, init=False, repr=False)

    last_run_started: Optional[datetime] = field(default=None, init=False)
    last_run_finished: Optional[datetime] = field(default=None, init=False)

    async def _call(self) -> Any:
        res = self.func(*self.args, **self.kwargs)
        if asyncio.iscoroutine(res) or isinstance(res, Coroutine) or isinstance(res, Awaitable):
            return await res
        return await asyncio.to_thread(lambda: res)


class AsyncScheduler:
    """
    Неблокирующий асинхронный планировщик поверх ``asyncio``.

    Использует приоритетную очередь (heap) для выбора ближайшего запуска
    и условную переменную для кооперативного ожидания/пробуждения.

    Возможности
    ------------
    * Добавление/удаление задач (``add_job``, ``remove_job``).
    * Пауза/резюмирование цикла (``pause``, ``resume``).
    * Запуск/остановка планировщика (``start``, ``shutdown``).
    * Поддержка триггеров: ``DateTrigger``, ``IntervalTrigger``,
      ``DailyTrigger``, ``WeeklyTrigger``, ``MonthlyDayTrigger``.
    * Ретраи задач с экспоненциальной задержкой (``RetryPolicy``).
    * Схлопывание пропусков (``coalesce``) и допускаемые мизфайры (``misfire_grace``).
    * Случайный джиттер стартов для развязки пикирования (``jitter``).

    Ограничения
    ------------
    * Хранение состояния — в памяти процесса. Для персистентности
      добавьте собственный слой сериализации ``Job`` и триггеров.
    * Все времена интерпретируются в локальной тайм-зоне процесса,
      если иное явно не задано в полях, поддерживающих ``tzinfo``.
    """

    def __init__(self):
        self._heap: list[Tuple[float, int, str, Job]] = []
        self._seq = itertools.count()
        self._jobs: dict[str, Job] = {}
        self._cv = asyncio.Condition()
        self._running = False
        self._paused = False
        self._runner_task: Optional[asyncio.Task] = None

    def add_job(self, job: Job) -> None:
        """
        Добавить задачу в планировщик и запланировать её первый запуск.

        :param job: Экземпляр ``Job``.
        :raises ValueError: Если задача с таким ``id`` уже существует.
        """
        if job.id in self._jobs:
            raise ValueError(f"Job with id '{job.id}' already exists")
        self._jobs[job.id] = job
        nxt = job.trigger.next(_now())
        if nxt is None:
            _LOGGER.warning(f"Job {job.id} has no next trigger for now")
            return
        when = self._with_jitter(nxt, job.jitter)
        self._push(when, job)

        async def notify():
            async with self._cv:
                self._cv.notify_all()

        _LOGGER.debug(f"Adding job {job.id}")
        asyncio.create_task(notify())

    def remove_job(self, job_id: str) -> bool:
        """
        Удалить задачу из планировщика.

        :param job_id: Идентификатор задачи.
        :return: ``True`` если задача была найдена и помечена как отменённая, иначе ``False``.
        """
        job = self._jobs.pop(job_id, None)
        if job is None:
            return False
        job._cancelled = True
        _LOGGER.debug(f"Removing job {job_id}")
        return True

    def get_job(self, job_id: str) -> Optional[Job]:
        """
        Найти задачу по идентификатору.

        :param job_id: Идентификатор задачи.
        :return: Экземпляр ``Job`` или ``None``, если не найден.
        """
        return self._jobs.get(job_id)

    def list_jobs(self) -> list[Job]:
        """
        Перечислить все задачи, известные планировщику.

        :return: Список экземпляров ``Job``.
        """
        return list(self._jobs.values())

    async def start(self) -> None:
        """
        Запустить цикл планировщика (неблокирующе).

        Создаёт внутреннюю задачу ``_run_loop``.
        Повторные вызовы безопасны.
        """
        if self._running:
            _LOGGER.warning("Scheduler already running")
            return
        self._running = True
        self._runner_task = asyncio.create_task(self._run_loop())

    async def shutdown(self) -> None:
        """
        Остановить цикл планировщика и дождаться его завершения.
        """
        self._running = False
        async with self._cv:
            self._cv.notify_all()
        if self._runner_task:
            try:
                await self._runner_task
            finally:
                self._runner_task = None

    def pause(self) -> None:
        """
        Поставить планировщик на паузу (запуски временно не исполняются).
        """
        _LOGGER.debug("Pausing scheduler")
        self._paused = True

    def resume(self) -> None:
        """
        Снять планировщик с паузы и продолжить работу.
        """
        _LOGGER.debug("Resuming scheduler")
        self._paused = False

        async def notify():
            async with self._cv:
                self._cv.notify_all()

        asyncio.create_task(notify())

    def _push(self, when: datetime, job: Job) -> None:
        """
        Поместить запуск задачи в приоритетную очередь.

        Элемент очереди представляет собой кортеж
        ``(timestamp, sequence, job_id, job)``, где:
        - ``timestamp`` — Unix-время ближайшего запуска в секундах (float);
        - ``sequence`` — монотонно возрастающий счётчик для детерминизма при равных ``timestamp``;
        - ``job_id`` — строковый идентификатор задачи;
        - ``job`` — сам объект ``Job``.

        :param when: Абсолютное время следующего запуска (локальное, с tzinfo).
        :param job: Объект задачи.
        :return: ``None``.
        :raises ValueError: Не выбрасывает. Предполагается, что валидность ``job`` проверена ранее.
        """
        heapq.heappush(self._heap, (when.timestamp(), next(self._seq), job.id, job))

    def _with_jitter(self, when: datetime, jitter: float) -> datetime:
        """
        Добавить случайный сдвиг (джиттер) к моменту запуска.

        При ненулевом ``jitter`` результирующее время равномерно смещается
        на интервал ``[-jitter, +jitter]`` секунд. Используется для уменьшения
        пиков нагрузки при одновременном старте множества задач.

        :param when: Базовое время запуска.
        :param jitter: Максимальное абсолютное смещение в секундах. Если ``<= 0``, возвращается ``when``.
        :return: Скорректированное время запуска.
        """
        if jitter and jitter > 0:
            return when + timedelta(seconds=random.uniform(-jitter, jitter))
        return when

    def _drain(self) -> None:
        """
        Лениво очистить «голову» кучи от отменённых или неактуальных элементов.

        В очереди могут оставаться устаревшие записи (например, после ``remove_job``),
        поэтому метод удаляет элементы из вершины, пока там находится:
        - задача, помеченная как отменённая (``job._cancelled is True``),
        - или запись с ``job_id``, которого уже нет в ``self._jobs``.

        :return: ``None``.
        """
        while self._heap and (self._heap[0][3]._cancelled or self._heap[0][2] not in self._jobs):
            heapq.heappop(self._heap)

    async def _run_loop(self) -> None:
        """
        Главный цикл планировщика.

        Алгоритм:

        1. Очистить «голову» очереди вызовом ``_drain``.
        2. Если планировщик на паузе или очередь пуста — ждать сигнала через ``Condition``.
        3. Иначе вычислить время до ближайшего запуска и подождать этот интервал
           (либо проснуться раньше, если пришло уведомление о новом событии).
        4. Когда время наступило — извлечь элемент и инициировать исполнение задачи
           через ``asyncio.create_task`` вызовом ``_execute_job``.

        Важные детали:
        - Ожидание реализовано через ``asyncio.Condition`` с ``wait_for(timeout=delay)``:
          это позволяет кооперативно просыпаться при добавлении новых задач/резюме.
        - Сам запуск задачи выполняется **параллельно** в отдельной корутине,
          чтобы цикл мог продолжить планирование других задач.

        :return: ``None``. Завершается при остановке планировщика (``shutdown``).
        """
        try:
            while self._running:
                self._drain()

                async with self._cv:
                    if not self._heap or self._paused:
                        await self._cv.wait()
                        continue

                    ts, _, job_id, job = self._heap[0]
                    now_ts = _now().timestamp()
                    delay = ts - now_ts
                    if delay > 0:
                        try:
                            await asyncio.wait_for(self._cv.wait(), timeout=delay)
                            continue
                        except asyncio.TimeoutError:
                            pass

                self._drain()
                if not self._heap:
                    continue
                ts, _, job_id, job = heapq.heappop(self._heap)
                if job._cancelled or job_id not in self._jobs:
                    continue

                asyncio.create_task(self._execute_job(job))
        finally:
            self._heap.clear()

    async def _execute_job(self, job: Job) -> None:
        """
        Выполнить задачу и перепланировать следующий запуск (если он есть).

        Шаги:
        1. Зафиксировать время старта (``last_run_started``).
        2. Предварительно вычислить ``next_time`` (для fixed-rate). В режиме fixed-delay
           откладывать расчёт до окончания выполнения.
        3. Выполнить функцию задачи с учётом политики повторов ``RetryPolicy``:
           при исключении пробовать ещё ``attempts`` раз с экспоненциальной задержкой.
        4. Зафиксировать время окончания (``last_run_finished``) и увеличить счётчик запусков.
        5. Для ``IntervalTrigger`` + ``fixed_delay=True`` — уведомить триггер о времени завершения,
           вычислить следующий момент от конца выполнения.
        6. Проверить лимит ``max_runs`` — при достижении удалить задачу.
        7. Если есть следующий запуск:
           - учесть коалессацию и допуск просрочки (``coalesce``, ``misfire_grace``);
           - применить джиттер;
           - поместить в очередь и разбудить основной цикл.

        Исключения из ``func``:
        - Если не удовлетворяют ``retry.retry_exceptions`` или исчерпаны попытки,
          ошибка считается финальной и ретраи прекращаются. Логирование оставлено на усмотрение пользователя.

        :param job: Объект ``Job`` для исполнения.
        :return: ``None``.
        """
        started = _now()
        job.last_run_started = started

        next_time = job.trigger.next(started)
        if isinstance(job.trigger, IntervalTrigger) and job.fixed_delay:
            next_time = None

        attempt = 0
        while True:
            try:
                await job._call()
                break
            except Exception as e:
                attempt += 1
                if attempt > job.retry.attempts or not isinstance(e, job.retry.retry_exceptions):
                    _LOGGER.error(f"[{job.id}] error: {e!r}")
                    break
                delay = job.retry.next_delay(attempt - 1)
                await asyncio.sleep(delay)

        finished = _now()
        job.last_run_finished = finished
        job._run_count += 1

        if isinstance(job.trigger, IntervalTrigger) and job.fixed_delay:
            job.trigger.notify_finished(finished)
            next_time = job.trigger.next(finished)

        if job.max_runs is not None and job._run_count >= job.max_runs:
            self.remove_job(job.id)
            return

        if next_time is not None:
            now = _now()
            if job.coalesce and next_time + timedelta(seconds=job.misfire_grace) < now:
                while True:
                    n2 = job.trigger.next(now)
                    if n2 is None:
                        break
                    if n2 + timedelta(seconds=job.misfire_grace) >= now:
                        next_time = n2
                        break
                    next_time = n2

            next_time = self._with_jitter(next_time, job.jitter)
            self._push(next_time, job)
            async with self._cv:
                self._cv.notify_all()