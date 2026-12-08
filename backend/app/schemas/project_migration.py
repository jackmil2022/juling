"""HTTP schemas for project migration."""

from pydantic import BaseModel


class AcknowledgeReportRequest(BaseModel):
    #: 用户看过的那份报告的生成时间。盘上已换成另一份报告（之后又升级过）时不确认，新报告照常提示。
    migrated_at: str
