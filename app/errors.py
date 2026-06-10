"""Shared custom exceptions.

Exceptions have been distributed to the modules that raise them:
  UnsupportedFileTypeError, EmptyDocumentError  →  app.services.parser
  LLMExtractionError                            →  app.services.llm_service
  ResumeNotFoundError                           →  app.main (web-layer concern)

This file is kept as a consolidation point if future exceptions span multiple
modules and do not have a clear owner.
"""
