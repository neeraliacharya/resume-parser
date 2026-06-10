"""Pydantic v2 models for extracted resume data and API responses."""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ── Status ────────────────────────────────────────────────────────────────────

class Status(str, Enum):
    """Processing status of a resume document."""

    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


# ── Extracted data models ─────────────────────────────────────────────────────

class ContactInfo(BaseModel):
    """Personal / contact details parsed from the resume."""

    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    linkedin: Optional[str] = None
    github: Optional[str] = None
    website: Optional[str] = None
    blog: Optional[str] = None
    twitter: Optional[str] = None
    other_links: list[str] = Field(
        default_factory=list,
        description="Any additional URLs found in the resume (portfolio, Kaggle, Medium, etc.)",
    )


class WorkExperience(BaseModel):
    """A single employment entry."""

    company: Optional[str] = None
    role: Optional[str] = None
    project_name: Optional[str] = Field(
        default=None,
        description="Name of the primary project worked on in this role, if stated",
    )
    location: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration: Optional[str] = None
    responsibilities: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(
        default_factory=list,
        description="Quantified accomplishments and impact statements",
    )
    technologies: list[str] = Field(
        default_factory=list,
        description="Technologies and tools used in this role",
    )


class Education(BaseModel):
    """A single academic qualification."""

    institution: Optional[str] = None
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    year: Optional[str] = None
    gpa: Optional[str] = None
    honors: Optional[str] = None
    activities: list[str] = Field(
        default_factory=list,
        description="Clubs, societies, student organisations",
    )


class Certification(BaseModel):
    """A professional certification or license."""

    name: Optional[str] = None
    issuer: Optional[str] = None
    year: Optional[str] = None
    expiry: Optional[str] = None
    credential_id: Optional[str] = None
    url: Optional[str] = None


class Award(BaseModel):
    """An award, honour, scholarship, or recognition."""

    title: Optional[str] = None
    issuer: Optional[str] = None
    year: Optional[str] = None
    description: Optional[str] = None


class Project(BaseModel):
    """A personal, academic, or open-source project."""

    name: Optional[str] = None
    description: Optional[str] = None
    url: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    technologies: list[str] = Field(default_factory=list)
    highlights: list[str] = Field(
        default_factory=list,
        description="Key outcomes, metrics, or achievements for this project",
    )


class Publication(BaseModel):
    """A paper, article, blog post, talk, or patent."""

    title: Optional[str] = None
    publisher: Optional[str] = None
    year: Optional[str] = None
    url: Optional[str] = None
    description: Optional[str] = None


class Language(BaseModel):
    """A spoken or written language and proficiency level."""

    language: Optional[str] = None
    proficiency: Optional[str] = None  # e.g. Native, Fluent, Intermediate, Basic


class VolunteerWork(BaseModel):
    """Volunteer or non-profit work experience."""

    organization: Optional[str] = None
    role: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    description: Optional[str] = None


class ResumeData(BaseModel):
    """All structured data extracted from a resume.

    Every field is Optional or defaults to an empty list so that a resume
    missing any section still passes validation.
    """

    contact: Optional[ContactInfo] = None
    summary: Optional[str] = None
    work_experience: list[WorkExperience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    awards: list[Award] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    publications: list[Publication] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)
    volunteer_work: list[VolunteerWork] = Field(default_factory=list)
    interests: list[str] = Field(
        default_factory=list,
        description="Hobbies, interests, personal activities",
    )
    references: list[str] = Field(
        default_factory=list,
        description="Reference entries or 'References available on request'",
    )


# ── API response models ───────────────────────────────────────────────────────

class UploadResponse(BaseModel):
    """Envelope returned by POST /api/upload and GET /api/resume/{id}."""

    document_id: str
    filename: str
    status: Status
    data: Optional[ResumeData] = None


class ErrorResponse(BaseModel):
    """Standard error envelope."""

    detail: str
    status_code: int
