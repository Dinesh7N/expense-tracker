from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Upload(Base):
    __tablename__ = "uploads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String, nullable=False)
    file_hash: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    source_type: Mapped[str] = mapped_column(String, nullable=False)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    statement_month: Mapped[str | None] = mapped_column(String)
    statement_from: Mapped[object | None] = mapped_column(Date)
    statement_to: Mapped[object | None] = mapped_column(Date)
    transaction_count: Mapped[int | None] = mapped_column(Integer)
    uploaded_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())

    account = relationship("Account", back_populates="uploads")
    transactions = relationship(
        "Transaction", back_populates="upload", cascade="all, delete-orphan"
    )
