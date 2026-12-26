from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from functools import wraps
import sqlite3
from typing import Any


def log_action(message: str):
    """Декоратор, выводящий сообщение перед выполнением функции."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            print(f"[LOG] {message}")
            return func(*args, **kwargs)
        return wrapper
    return decorator


class JsonExportMixin:
    """Mixin для преобразования информации о книге в словарь."""

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "type": self.__class__.__name__,
            "title": getattr(self, "title", None),
            "author": getattr(self, "author", None),
            "year": getattr(self, "year", None),
        }
        if hasattr(self, "duration"):
            data["duration"] = getattr(self, "duration")
        return data


class LibraryItem(ABC):
    """Абстрактный класс элемента библиотеки."""

    def __init__(self, title: str) -> None:
        self.title = title

    @property
    def title(self) -> str:
        return self.__title

    @title.setter
    def title(self, value: str) -> None:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Название книги не может быть пустым.")
        self.__title = cleaned

    @abstractmethod
    def get_info(self) -> str:
        """Возвращает информацию об элементе библиотеки."""


class Book(LibraryItem, JsonExportMixin):
    """Базовый класс книги (множественное наследование: LibraryItem + JsonExportMixin)."""

    def __init__(self, title: str, author: str, year: int, book_id: int | None = None) -> None:
        if not self.is_valid_year(year):
            raise ValueError(f"Некорректный год выпуска: {year}")
        super().__init__(title)
        self.author = author.strip()
        self.year = int(year)
        self.id = book_id

    @staticmethod
    def is_valid_year(year: int) -> bool:
        current_year = datetime.now().year
        return isinstance(year, int) and 1450 <= year <= current_year

    @classmethod
    def from_tuple(cls, row: tuple[Any, ...]) -> Book:
        """Создаёт Book или AudioBook из готового набора данных."""
        book_id, title, author, year = row[0], row[1], row[2], row[3]
        item_type = row[4] if len(row) > 4 else "Book"
        duration = row[5] if len(row) > 5 else None
        if item_type == "AudioBook":
            return AudioBook(title, author, year, duration or 0, book_id=book_id)
        return cls(title, author, year, book_id=book_id)

    def get_info(self) -> str:
        return f"Книга: «{self.title}» — {self.author} ({self.year})"

    def __str__(self) -> str:
        prefix = f"[{self.id}] " if self.id is not None else ""
        return f"{prefix}{self.get_info()}"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Book):
            return NotImplemented
        return self.title.lower() == other.title.lower()


class AudioBook(Book):
    """Аудиокнига с длительностью (в минутах)."""

    def __init__(
        self,
        title: str,
        author: str,
        year: int,
        duration: int,
        book_id: int | None = None,
    ) -> None:
        if duration <= 0:
            raise ValueError("Длительность должна быть больше 0.")
        super().__init__(title, author, year, book_id=book_id)
        self.duration = int(duration)

    def get_info(self) -> str:
        return (
            f"Аудиокнига: «{self.title}» — {self.author} "
            f"({self.year}, {self.duration} мин)"
        )


class LibraryRepository:
    """CRUD-операции с SQLite3."""

    def __init__(self, db_path: str = "library.db") -> None:
        self.conn = sqlite3.connect(db_path)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create_table()

    def _create_table(self) -> None:
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                author TEXT NOT NULL,
                year INTEGER NOT NULL,
                item_type TEXT NOT NULL DEFAULT 'Book',
                duration INTEGER
            )
        """)
        self.conn.commit()

    @log_action("Добавление книги в базу данных")
    def add_book(self, book: Book) -> int:
        item_type = "AudioBook" if isinstance(book, AudioBook) else "Book"
        duration = book.duration if isinstance(book, AudioBook) else None
        cur = self.conn.execute(
            """
            INSERT INTO books (title, author, year, item_type, duration)
            VALUES (?, ?, ?, ?, ?)
            """,
            (book.title, book.author, book.year, item_type, duration),
        )
        self.conn.commit()
        book.id = cur.lastrowid
        return int(cur.lastrowid)

    @log_action("Просмотр всех книг из базы данных")
    def get_all_books(self) -> list[Book]:
        rows = self.conn.execute(
            "SELECT id, title, author, year, item_type, duration FROM books ORDER BY id"
        ).fetchall()
        return [Book.from_tuple(row) for row in rows]

    @log_action("Обновление информации о книге")
    def update_book(
        self,
        book_id: int,
        title: str,
        author: str,
        year: int,
        duration: int | None = None,
    ) -> bool:
        if not Book.is_valid_year(year):
            raise ValueError("Некорректный год выпуска.")
        cur = self.conn.execute(
            """
            UPDATE books
            SET title = ?, author = ?, year = ?, duration = ?
            WHERE id = ?
            """,
            (title.strip(), author.strip(), int(year), duration, book_id),
        )
        self.conn.commit()
        return cur.rowcount > 0

    @log_action("Удаление книги из базы данных")
    def delete_book(self, book_id: int) -> bool:
        cur = self.conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
        self.conn.commit()
        return cur.rowcount > 0

    def close(self) -> None:
        self.conn.close()


def find_book_by_title(books: list[Book], target_title: str) -> tuple[Book | None, int]:
    """Линейный поиск по списку с подсчётом количества проверок."""
    target = Book(target_title, "Unknown", 2000)
    checks = 0
    for book in books:
        checks += 1
        if book == target:
            return book, checks
    return None, checks


def run_cli() -> None:
    repo = LibraryRepository("library.db")
    try:
        while True:
            print("\n=== СИСТЕМА УЧЁТА КНИГ ===")
            print("1. Добавить книгу")
            print("2. Добавить аудиокнигу")
            print("3. Просмотреть все книги")
            print("4. Найти книгу по названию")
            print("5. Изменить книгу")
            print("6. Удалить книгу")
            print("7. Экспорт в словарь (JSON-формат)")
            print("0. Выход")
            choice = input("Выберите действие: ").strip()

            try:
                if choice == "1":
                    title = input("Название: ")
                    author = input("Автор: ")
                    year = int(input("Год выпуска: "))
                    book_id = repo.add_book(Book(title, author, year))
                    print(f"Добавлено (ID: {book_id})")
                elif choice == "2":
                    title = input("Название: ")
                    author = input("Автор: ")
                    year = int(input("Год выпуска: "))
                    duration = int(input("Длительность (мин): "))
                    book_id = repo.add_book(AudioBook(title, author, year, duration))
                    print(f"Аудиокнига добавлена (ID: {book_id})")
                elif choice == "3":
                    books = repo.get_all_books()
                    if not books:
                        print("Книг пока нет.")
                    for b in books:
                        print(b)
                elif choice == "4":
                    query = input("Введите название: ")
                    books = repo.get_all_books()
                    found, checks = find_book_by_title(books, query)
                    print(f"Найдено: {found}" if found else "Книга не найдена.")
                    print(f"Количество проверок: {checks}")
                elif choice == "5":
                    book_id = int(input("ID книги: "))
                    title = input("Новое название: ")
                    author = input("Новый автор: ")
                    year = int(input("Новый год: "))
                    dur_raw = input("Длительность (мин, Enter если обычная): ").strip()
                    duration = int(dur_raw) if dur_raw else None
                    ok = repo.update_book(book_id, title, author, year, duration)
                    print("Обновлено." if ok else "ID не найден.")
                elif choice == "6":
                    book_id = int(input("ID книги для удаления: "))
                    ok = repo.delete_book(book_id)
                    print("Удалено." if ok else "ID не найден.")
                elif choice == "7":
                    for b in repo.get_all_books():
                        print(b.to_dict())
                elif choice == "0":
                    break
                else:
                    print("Неверный пункт.")
            except ValueError as e:
                print(f"Ошибка: {e}")
    finally:
        repo.close()


if __name__ == "__main__":
    run_cli()
# End of library-exam CLI
