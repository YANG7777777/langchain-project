from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.core.database import Base


class ClockRecord(Base):
    __tablename__ = "clock_records"
    # 一人一天一条，由数据库保证，替代应用层「先查后插」的 TOCTOU 判断
    __table_args__ = (UniqueConstraint("employee_id", "date", name="uk_clock_employee_date"),)

    id = Column(Integer, primary_key=True, index=True)

    employee_id = Column(
        Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )

    employee_name = Column(String(100), nullable=True)

    clock_in_time = Column(DateTime(timezone=True), nullable=True)

    clock_out_time = Column(DateTime(timezone=True), nullable=True)

    date = Column(Date, nullable=False, index=True, comment="打卡日期")

    status = Column(Integer, nullable=True, default=0, comment="0-未完成 1-已上班打卡 2-已完成")

    remark = Column(String(500), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
