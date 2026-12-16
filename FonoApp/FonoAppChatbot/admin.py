from django.contrib import admin

from FonoAppChatbot.models import FonoApp_Chatbot_Autorizado, FonoApp_Chatbot_Configuracion, FonoApp_Chatbot_Nodo

admin.site.register(FonoApp_Chatbot_Configuracion)
admin.site.register(FonoApp_Chatbot_Nodo)
admin.site.register(FonoApp_Chatbot_Autorizado)
