from django.shortcuts import render

# Create your views here.
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.utils import get_user_company
from .serializers import ChatRequestSerializer
from .services import AIService


class AIChatAPIView(APIView):
    """
    POST /api/ai/chat/

    Accepts a natural language question and returns
    an AI-generated response backed by ERP data.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role is not None and not request.user.has_perm_code("ai.chat"):
            return Response(
                {"error": "You do not have permission to use AI Copilot."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        question = serializer.validated_data["question"]
        history  = serializer.validated_data.get(
            "conversation_history", []
        )

        service = AIService()

        result = service.chat(
            question=question,
            company=get_user_company(request.user),
            user=request.user,
            conversation_history=history,
        )

        return Response(
            result,
            status=status.HTTP_200_OK,
        )


class AIHealthCheckAPIView(APIView):
    """
    GET /api/ai/health/

    Returns whether Ollama is reachable.
    Useful for the React frontend to show
    AI availability status.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):

        from ai.llm.ollama_client import OllamaClient
        from ai.constants import OLLAMA_MODEL

        client = OllamaClient()
        available = client.is_available()

        return Response(
            {
                "ollama_available": available,
                "model":            OLLAMA_MODEL,
                "status":           "online" if available else "offline",
            },
            status=status.HTTP_200_OK,
        )