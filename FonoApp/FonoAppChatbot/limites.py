"""Límites de negocio del árbol del chatbot (compartidos por models y queryset)."""

# Un árbol más profundo o con más opciones por nivel deja de ser usable en un
# chat de celular.
PROFUNDIDAD_MAXIMA = 5
OPCIONES_MAXIMAS_POR_NIVEL = 12
LARGO_MAXIMO_PREGUNTA = 200
