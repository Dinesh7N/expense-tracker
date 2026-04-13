from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class TransferLink(Base):
    __tablename__ = "transfer_links"
    __table_args__ = (
        UniqueConstraint("transaction_id_1", "transaction_id_2", name="uq_transfer_links_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id_1: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False
    )
    transaction_id_2: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False
    )
    link_type: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())

    transaction_1 = relationship("Transaction", foreign_keys=[transaction_id_1])
    transaction_2 = relationship("Transaction", foreign_keys=[transaction_id_2])
