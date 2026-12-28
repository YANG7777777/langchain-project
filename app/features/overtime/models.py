from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, Time
from sqlalchemy.sql import func

from app.core.database import Base


class OvertimeRequest(Base):
    __tablename__ = "overtime_requests"

    id = Column(Integer, primary_key=True, index=True)

    # 列名沿用 user_id 以保持接口返回体兼容，但它引用的是 employees.id
    user_id = Column(
        Integer,
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="申请人，引用 employees.id",
    )

    user_name = Column(String(100), nullable=False)

    overtime_date = Column(Date, nullable=False)

    start_time = Column(Time, nullable=False)

    end_time = Column(Time, nullable=False)

    reason = Column(String(500), nullable=True)

    status = Column(Integer, nullable=True, default=0, comment="0-待审批 1-已批准 2-已拒绝")

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
