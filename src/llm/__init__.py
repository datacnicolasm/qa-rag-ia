"""Integración desacoplada con el modelo LLM de Databricks."""

from src.llm.service import generate_executive_summary

__all__ = ["generate_executive_summary"]
