from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship
from .db import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    memberships = relationship("Membership", back_populates="user")

class Organization(Base):
    __tablename__ = "organizations"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    industry = Column(String, default="Technology")
    size = Column(String, default="1-50")
    processes_personal_data = Column(Boolean, default=True)
    regulated_financial = Column(Boolean, default=False)

class Membership(Base):
    __tablename__ = "memberships"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    organization_id = Column(Integer, ForeignKey("organizations.id"))
    role = Column(String, default="Owner")
    user = relationship("User", back_populates="memberships")

class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), index=True)
    filename = Column(String, nullable=False)
    content_type = Column(String)
    file_path = Column(String)
    text = Column(Text)
    file_hash = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)

class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), index=True)
    document_id = Column(Integer, ForeignKey("documents.id"))
    text = Column(Text)
    page = Column(Integer)
    chunk_index = Column(Integer)

class Assessment(Base):
    __tablename__ = "assessments"
    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), index=True)
    name = Column(String, nullable=False)
    frameworks = Column(JSON, default=list)
    status = Column(String, default="queued")
    progress = Column(Integer, default=0)
    score = Column(Float, default=0)
    basic_mode = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class ControlResult(Base):
    __tablename__ = "control_results"
    id = Column(Integer, primary_key=True)
    assessment_id = Column(Integer, ForeignKey("assessments.id"), index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), index=True)
    framework = Column(String)
    control_id = Column(String)
    title = Column(String)
    theme = Column(String)
    status = Column(String)
    confidence = Column(Integer)
    evidence_excerpt = Column(Text)
    source_file = Column(String)
    page = Column(Integer)
    likelihood = Column(Integer)
    impact = Column(Integer)
    risk_level = Column(String)
    business_impact = Column(Text)
    remediation = Column(JSON)

class RiskItem(Base):
    __tablename__ = "risk_items"
    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), index=True)
    title = Column(String)
    owner = Column(String)
    due_date = Column(String)
    status = Column(String, default="Open")
    likelihood = Column(Integer)
    impact = Column(Integer)
    risk_level = Column(String)

class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), index=True)
    title = Column(String)
    status = Column(String, default="To Do")
    owner = Column(String)

class GeneratedPolicy(Base):
    __tablename__ = "generated_policies"
    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), index=True)
    title = Column(String)
    content = Column(Text)

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), index=True)
    assessment_id = Column(Integer, ForeignKey("assessments.id"))
    role = Column(String)
    content = Column(Text)
    sources = Column(JSON)

class UsageCounter(Base):
    __tablename__ = "usage_counters"
    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), index=True)
    month = Column(String)
    assessments = Column(Integer, default=0)
