"""Streamlit web UI for the Resume Parser.

Communicates with the FastAPI backend exclusively via httpx.
Never imports anything from app/.
"""

import os
from typing import Any, Optional

import httpx
import streamlit as st

# ── Configuration ─────────────────────────────────────────────────────────────

API_BASE_URL: str = os.environ.get("API_BASE_URL", "http://localhost:8000").rstrip("/")
UPLOAD_ENDPOINT: str = f"{API_BASE_URL}/api/upload"
LOOKUP_ENDPOINT: str = f"{API_BASE_URL}/api/resume"
TIMEOUT_SECONDS: float = 120.0

# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Resume Parser",
    page_icon="📄",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# ── Global CSS ────────────────────────────────────────────────────────────────

st.markdown(
    """
    <style>
    .skill-chip {
        display: inline-block;
        background: #eaf4fb;
        color: #154360;
        padding: 5px 14px;
        border-radius: 20px;
        margin: 3px 2px;
        font-size: 0.84rem;
        font-weight: 500;
        border: 1px solid #aed6f1;
    }
    .interest-chip {
        display: inline-block;
        background: #fef9e7;
        color: #7d6608;
        padding: 5px 14px;
        border-radius: 20px;
        margin: 3px 2px;
        font-size: 0.84rem;
        font-weight: 500;
        border: 1px solid #f9e79f;
    }
    .tech-chip {
        display: inline-block;
        background: #eafaf1;
        color: #1e8449;
        padding: 3px 10px;
        border-radius: 20px;
        margin: 2px 2px;
        font-size: 0.78rem;
        font-weight: 500;
        border: 1px solid #a9dfbf;
    }
    .info-card {
        background: #fafbfc;
        border-left: 4px solid #2980b9;
        padding: 12px 16px;
        border-radius: 0 6px 6px 0;
        margin-bottom: 8px;
        line-height: 1.6;
    }
    .award-card {
        background: #fdfefe;
        border-left: 4px solid #f39c12;
        padding: 12px 16px;
        border-radius: 0 6px 6px 0;
        margin-bottom: 8px;
        line-height: 1.6;
    }
    .project-card {
        background: #fdfefe;
        border-left: 4px solid #8e44ad;
        padding: 12px 16px;
        border-radius: 0 6px 6px 0;
        margin-bottom: 8px;
        line-height: 1.6;
    }
    .pub-card {
        background: #fdfefe;
        border-left: 4px solid #16a085;
        padding: 12px 16px;
        border-radius: 0 6px 6px 0;
        margin-bottom: 8px;
        line-height: 1.6;
    }
    .doc-badge {
        font-family: monospace;
        font-size: 0.8rem;
        color: #444;
        background: #efefef;
        padding: 3px 9px;
        border-radius: 4px;
    }
    .card-label {
        font-size: 0.78rem;
        color: #888;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ── API helpers ───────────────────────────────────────────────────────────────

def _post_upload(file_bytes: bytes, filename: str) -> tuple[int, dict[str, Any]]:
    """POST the file to ``/api/upload`` and return *(status_code, response_dict)*."""
    mime = (
        "application/pdf"
        if filename.lower().endswith(".pdf")
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    try:
        with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
            resp = client.post(
                UPLOAD_ENDPOINT,
                files={"file": (filename, file_bytes, mime)},
            )
        return resp.status_code, resp.json()
    except httpx.TimeoutException:
        return 504, {"detail": "Request timed out. The server took too long to respond."}
    except httpx.ConnectError:
        return 503, {
            "detail": (
                f"Could not connect to API at {API_BASE_URL}. "
                "Is the backend running?"
            )
        }
    except Exception as exc:  # noqa: BLE001
        return 500, {"detail": f"Unexpected client error: {exc}"}


def _get_resume(document_id: str) -> tuple[int, dict[str, Any]]:
    """GET ``/api/resume/{document_id}`` and return *(status_code, response_dict)*."""
    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(f"{LOOKUP_ENDPOINT}/{document_id.strip()}")
        return resp.status_code, resp.json()
    except httpx.ConnectError:
        return 503, {
            "detail": (
                f"Could not connect to API at {API_BASE_URL}. "
                "Is the backend running?"
            )
        }
    except Exception as exc:  # noqa: BLE001
        return 500, {"detail": f"Unexpected client error: {exc}"}


# ── Rendering helpers ─────────────────────────────────────────────────────────

def _text(value: Any) -> Optional[str]:
    """Return a non-empty stripped string or ``None``."""
    s = str(value).strip() if value else ""
    return s or None


_CHIPS_PER_ROW = 20  # st.markdown truncates very long HTML; batch to stay safe


def _chips(items: list[str], css_class: str = "skill-chip") -> None:
    """Render a list of strings as coloured pill chips.

    Items are rendered in batches of ``_CHIPS_PER_ROW`` so that a single
    ``st.markdown`` call never carries more HTML than Streamlit can render
    reliably (some versions silently truncate long unsafe_allow_html blocks).
    """
    clean = [str(item).strip() for item in items if item and str(item).strip()]
    if not clean:
        return
    for i in range(0, len(clean), _CHIPS_PER_ROW):
        batch = clean[i : i + _CHIPS_PER_ROW]
        html = " ".join(f'<span class="{css_class}">{item}</span>' for item in batch)
        st.markdown(html, unsafe_allow_html=True)
    st.write("")


def _section_header(title: str) -> None:
    st.markdown(f"### {title}")


def render_contact(contact: dict[str, Any]) -> None:
    """Render the contact information block with all available links."""
    name = _text(contact.get("name"))
    email = _text(contact.get("email"))
    phone = _text(contact.get("phone"))
    location = _text(contact.get("location"))
    linkedin = _text(contact.get("linkedin"))
    github = _text(contact.get("github"))
    website = _text(contact.get("website"))
    blog = _text(contact.get("blog"))
    twitter = _text(contact.get("twitter"))
    other_links: list[str] = contact.get("other_links") or []

    if name:
        st.markdown(f"## {name}")

    row1, row2, row3 = [], [], []
    if email:
        row1.append(f"📧 {email}")
    if phone:
        row1.append(f"📞 {phone}")
    if location:
        row1.append(f"📍 {location}")
    if linkedin:
        row2.append(f"🔗 [LinkedIn]({linkedin})")
    if github:
        row2.append(f"🐙 [GitHub]({github})")
    if website:
        row2.append(f"🌐 [Website]({website})")
    if blog:
        row2.append(f"✍️ [Blog]({blog})")
    if twitter:
        row2.append(f"🐦 [Twitter/X]({twitter})")
    for link in other_links:
        if link and link.strip():
            row3.append(f"🔗 [{link}]({link})")

    sep = "&nbsp;&nbsp;|&nbsp;&nbsp;"
    if row1:
        st.markdown(sep.join(row1), unsafe_allow_html=True)
    if row2:
        st.markdown(sep.join(row2), unsafe_allow_html=True)
    if row3:
        st.markdown(sep.join(row3), unsafe_allow_html=True)


def render_summary(summary: str) -> None:
    """Render the professional summary as a card."""
    _section_header("📝 Professional Summary")
    st.markdown(
        f"<div class='info-card'>{summary}</div>",
        unsafe_allow_html=True,
    )


def render_work_experience(experiences: list[dict[str, Any]]) -> None:
    """Render one expandable card per work experience entry."""
    _section_header("💼 Work Experience")
    for exp in experiences:
        role = _text(exp.get("role")) or "Role"
        company = _text(exp.get("company")) or "Company"
        project_name = _text(exp.get("project_name"))
        location = _text(exp.get("location"))
        start = _text(exp.get("start_date"))
        end = _text(exp.get("end_date"))
        duration = _text(exp.get("duration"))
        responsibilities: list[str] = exp.get("responsibilities") or []
        achievements: list[str] = exp.get("achievements") or []
        technologies: list[str] = exp.get("technologies") or []

        if start and end:
            date_label = f"{start} – {end}"
        elif start:
            date_label = f"{start} – Present"
        else:
            date_label = duration or ""

        header = f"{role} @ {company}"
        if project_name:
            header += f"  ·  {project_name}"
        if location:
            header += f" ({location})"

        with st.expander(header, expanded=False):
            if date_label:
                st.caption(date_label)
            if responsibilities:
                st.markdown("**Responsibilities**")
                for item in responsibilities:
                    st.markdown(f"- {item}")
            if achievements:
                st.markdown("**Achievements**")
                for item in achievements:
                    st.markdown(f"- {item}")
            if technologies:
                st.markdown("**Technologies**")
                _chips(technologies, "tech-chip")


def render_education(educations: list[dict[str, Any]]) -> None:
    """Render education entries as inline cards."""
    _section_header("🎓 Education")
    for edu in educations:
        degree = _text(edu.get("degree")) or ""
        field = _text(edu.get("field_of_study")) or ""
        institution = _text(edu.get("institution")) or ""
        year = _text(edu.get("year")) or ""
        gpa = _text(edu.get("gpa"))
        honors = _text(edu.get("honors"))
        activities: list[str] = edu.get("activities") or []

        title_parts = [p for p in [degree, field] if p]
        title = ", ".join(title_parts) if title_parts else "Qualification"

        extras = []
        if gpa:
            extras.append(f"GPA: {gpa}")
        if honors:
            extras.append(honors)
        if activities:
            extras.append(f"Activities: {', '.join(activities)}")

        extra_html = (
            "".join(f"<br/><span class='card-label'>{e}</span>" for e in extras)
            if extras
            else ""
        )
        year_html = f"<br/><span class='card-label'>{year}</span>" if year else ""
        inst_html = f"<br/>{institution}" if institution else ""

        st.markdown(
            f"<div class='info-card'>"
            f"<strong>{title}</strong>"
            f"{inst_html}"
            f"{year_html}"
            f"{extra_html}"
            f"</div>",
            unsafe_allow_html=True,
        )


def render_skills(skills: list[str]) -> None:
    """Render skills as coloured pill chips."""
    _section_header("🔧 Skills")
    _chips(skills, "skill-chip")


def render_certifications(certs: list[dict[str, Any]]) -> None:
    """Render certifications as compact cards."""
    _section_header("🏆 Certifications")
    for cert in certs:
        name = _text(cert.get("name")) or "Certification"
        issuer = _text(cert.get("issuer"))
        year = _text(cert.get("year"))
        expiry = _text(cert.get("expiry"))
        cred_id = _text(cert.get("credential_id"))
        url = _text(cert.get("url"))

        sub_parts = [p for p in [issuer, year] if p]
        if expiry:
            sub_parts.append(f"Expires: {expiry}")
        if cred_id:
            sub_parts.append(f"ID: {cred_id}")

        sub_html = (
            f"<br/><span class='card-label'>{' · '.join(sub_parts)}</span>"
            if sub_parts
            else ""
        )
        link_html = (
            f"<br/><a href='{url}' target='_blank' style='font-size:0.8rem'>Verify ↗</a>"
            if url
            else ""
        )
        st.markdown(
            f"<div class='info-card'><strong>🏅 {name}</strong>{sub_html}{link_html}</div>",
            unsafe_allow_html=True,
        )


def render_awards(awards: list[dict[str, Any]]) -> None:
    """Render awards and honours."""
    _section_header("🥇 Awards & Honours")
    for award in awards:
        title = _text(award.get("title")) or "Award"
        issuer = _text(award.get("issuer"))
        year = _text(award.get("year"))
        description = _text(award.get("description"))

        sub_parts = [p for p in [issuer, year] if p]
        sub_html = (
            f"<br/><span class='card-label'>{' · '.join(sub_parts)}</span>"
            if sub_parts
            else ""
        )
        desc_html = f"<br/>{description}" if description else ""
        st.markdown(
            f"<div class='award-card'><strong>🌟 {title}</strong>{sub_html}{desc_html}</div>",
            unsafe_allow_html=True,
        )


def render_projects(projects: list[dict[str, Any]]) -> None:
    """Render projects as expandable cards."""
    _section_header("🚀 Projects")
    for proj in projects:
        name = _text(proj.get("name")) or "Project"
        description = _text(proj.get("description"))
        url = _text(proj.get("url"))
        start = _text(proj.get("start_date"))
        end = _text(proj.get("end_date"))
        technologies: list[str] = proj.get("technologies") or []
        highlights: list[str] = proj.get("highlights") or []

        date_label = ""
        if start and end:
            date_label = f"{start} – {end}"
        elif start:
            date_label = f"{start} – Present"

        with st.expander(name, expanded=False):
            if date_label:
                st.caption(date_label)
            if description:
                st.markdown(description)
            if highlights:
                st.markdown("**Highlights**")
                for h in highlights:
                    st.markdown(f"- {h}")
            if technologies:
                _chips(technologies, "tech-chip")
            if url:
                st.markdown(f"[🔗 View Project]({url})")


def render_publications(publications: list[dict[str, Any]]) -> None:
    """Render publications, articles, and blog posts."""
    _section_header("📚 Publications & Writing")
    for pub in publications:
        title = _text(pub.get("title")) or "Publication"
        publisher = _text(pub.get("publisher"))
        year = _text(pub.get("year"))
        url = _text(pub.get("url"))
        description = _text(pub.get("description"))

        sub_parts = [p for p in [publisher, year] if p]
        sub_html = (
            f"<br/><span class='card-label'>{' · '.join(sub_parts)}</span>"
            if sub_parts
            else ""
        )
        desc_html = f"<br/>{description}" if description else ""
        link_html = (
            f"<br/><a href='{url}' target='_blank' style='font-size:0.8rem'>Read ↗</a>"
            if url
            else ""
        )
        st.markdown(
            f"<div class='pub-card'><strong>{title}</strong>{sub_html}{desc_html}{link_html}</div>",
            unsafe_allow_html=True,
        )


def render_languages(languages: list[dict[str, Any]]) -> None:
    """Render languages and proficiency levels."""
    _section_header("🌍 Languages")
    cols = st.columns(min(len(languages), 4))
    for i, lang in enumerate(languages):
        language = _text(lang.get("language")) or "Language"
        proficiency = _text(lang.get("proficiency")) or ""
        with cols[i % 4]:
            st.markdown(
                f"<div class='info-card' style='text-align:center'>"
                f"<strong>{language}</strong>"
                f"<br/><span class='card-label'>{proficiency}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )


def render_volunteer_work(volunteer: list[dict[str, Any]]) -> None:
    """Render volunteer / community experience."""
    _section_header("🤝 Volunteer Work")
    for vol in volunteer:
        org = _text(vol.get("organization")) or "Organisation"
        role = _text(vol.get("role"))
        start = _text(vol.get("start_date"))
        end = _text(vol.get("end_date"))
        description = _text(vol.get("description"))

        date_label = ""
        if start and end:
            date_label = f"{start} – {end}"
        elif start:
            date_label = f"{start} – Present"

        role_html = f"<br/>{role}" if role else ""
        date_html = f"<br/><span class='card-label'>{date_label}</span>" if date_label else ""
        desc_html = f"<br/>{description}" if description else ""

        st.markdown(
            f"<div class='info-card'>"
            f"<strong>{org}</strong>"
            f"{role_html}"
            f"{date_html}"
            f"{desc_html}"
            f"</div>",
            unsafe_allow_html=True,
        )


def render_interests(interests: list[str]) -> None:
    """Render interests and hobbies as chips."""
    _section_header("🎯 Interests & Hobbies")
    _chips(interests, "interest-chip")


def render_references(references: list[str]) -> None:
    """Render reference lines."""
    _section_header("👥 References")
    for ref in references:
        if ref and ref.strip():
            st.markdown(f"- {ref}")


def render_results(payload: dict[str, Any]) -> None:
    """Render the full ``UploadResponse`` payload as organised sections.

    Empty sections are silently skipped.
    """
    document_id: str = payload.get("document_id", "")
    filename: str = payload.get("filename", "")
    data: dict[str, Any] = payload.get("data") or {}

    st.success("Resume parsed successfully!")
    col_file, col_id = st.columns([2, 3])
    col_file.caption(f"📄 **{filename}**")
    col_id.markdown(
        f"Document ID: <span class='doc-badge'>{document_id}</span>",
        unsafe_allow_html=True,
    )
    st.divider()

    contact: dict[str, Any] = data.get("contact") or {}
    if any(v for v in contact.values() if v):
        render_contact(contact)
        st.divider()

    summary = _text(data.get("summary"))
    if summary:
        render_summary(summary)
        st.divider()

    experiences: list[dict] = data.get("work_experience") or []
    if experiences:
        render_work_experience(experiences)
        st.divider()

    educations: list[dict] = data.get("education") or []
    if educations:
        render_education(educations)
        st.divider()

    skills: list[str] = [s for s in (data.get("skills") or []) if s and s.strip()]
    if skills:
        render_skills(skills)
        st.divider()

    certs: list[dict] = data.get("certifications") or []
    if certs:
        render_certifications(certs)
        st.divider()

    awards: list[dict] = data.get("awards") or []
    if awards:
        render_awards(awards)
        st.divider()

    projects: list[dict] = data.get("projects") or []
    if projects:
        render_projects(projects)
        st.divider()

    publications: list[dict] = data.get("publications") or []
    if publications:
        render_publications(publications)
        st.divider()

    languages: list[dict] = data.get("languages") or []
    if languages:
        render_languages(languages)
        st.divider()

    volunteer: list[dict] = data.get("volunteer_work") or []
    if volunteer:
        render_volunteer_work(volunteer)
        st.divider()

    interests: list[str] = [i for i in (data.get("interests") or []) if i and str(i).strip()]
    if interests:
        render_interests(interests)
        st.divider()

    references: list[str] = [r for r in (data.get("references") or []) if r and str(r).strip()]
    if references:
        render_references(references)

    all_sections = [
        contact, summary, experiences, educations, skills, certs,
        awards, projects, publications, languages, volunteer, interests, references,
    ]
    if not any(all_sections):
        st.info("The resume was parsed but no structured data could be extracted.")


# ── Session state ─────────────────────────────────────────────────────────────

if "result_payload" not in st.session_state:
    st.session_state["result_payload"] = None
if "result_error" not in st.session_state:
    st.session_state["result_error"] = None

# ── Page layout ───────────────────────────────────────────────────────────────

st.title("📄 Resume Parser")
st.caption(f"LLM-powered resume extraction · API: `{API_BASE_URL}`")
st.divider()

tab_upload, tab_lookup = st.tabs(["Upload Resume", "Lookup by ID"])

with tab_upload:
    uploaded_file = st.file_uploader(
        "Choose a resume file",
        type=["pdf", "docx"],
        help="PDF and DOCX formats supported. Maximum size is set by the server.",
        label_visibility="collapsed",
    )
    extract_btn = st.button(
        "Extract",
        type="primary",
        disabled=uploaded_file is None,
        use_container_width=True,
        key="btn_extract",
    )
    if extract_btn and uploaded_file is not None:
        st.session_state["result_payload"] = None
        st.session_state["result_error"] = None
        with st.spinner("Extracting resume data — this may take a few seconds…"):
            status_code, response = _post_upload(
                uploaded_file.getvalue(), uploaded_file.name
            )
        if status_code == 200:
            st.session_state["result_payload"] = response
        else:
            detail = response.get("detail", f"Unexpected error (HTTP {status_code})")
            st.session_state["result_error"] = f"[HTTP {status_code}] {detail}"

with tab_lookup:
    doc_id_input = st.text_input(
        "Document ID",
        placeholder="Paste a document_id returned from a previous upload",
    )
    lookup_btn = st.button(
        "Lookup",
        type="secondary",
        disabled=not doc_id_input.strip(),
        use_container_width=True,
        key="btn_lookup",
    )
    if lookup_btn and doc_id_input.strip():
        st.session_state["result_payload"] = None
        st.session_state["result_error"] = None
        with st.spinner("Fetching stored resume…"):
            status_code, response = _get_resume(doc_id_input)
        if status_code == 200:
            st.session_state["result_payload"] = response
        else:
            detail = response.get("detail", f"Unexpected error (HTTP {status_code})")
            st.session_state["result_error"] = f"[HTTP {status_code}] {detail}"

if st.session_state["result_error"]:
    st.error(st.session_state["result_error"])

if st.session_state["result_payload"]:
    st.divider()
    render_results(st.session_state["result_payload"])
