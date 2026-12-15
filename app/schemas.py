from typing import Literal, Annotated
from pydantic import BaseModel, StringConstraints, Field, ConfigDict, model_validator
Priority = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
Status = Literal["OPEN", "IN_PROGRESS", "RESOLVED"]
Title = Annotated[str, StringConstraints(strip_whitespace=True,min_length=1,max_length=180)]
Description = Annotated[str, StringConstraints(strip_whitespace=True,min_length=1,max_length=4000)]
PosId = Annotated[int, Field(gt=0)]
class Login(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True,min_length=3,max_length=254)]
    password: Annotated[str, StringConstraints(min_length=1,max_length=256)]
class CreateIncident(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Title
    description: Description
    priority: Priority
    service_id: PosId
class UpdateIncident(BaseModel):
    model_config = ConfigDict(extra="forbid")
    priority: Priority | None = None
    status: Status | None = None
    assigned_to: PosId | None = None
    @model_validator(mode="after")
    def valid(self):
        if not self.model_fields_set or ("priority" in self.model_fields_set and self.priority is None) or ("status" in self.model_fields_set and self.status is None):
            raise ValueError("Modification vide ou priorité/statut null.")
        return self
