from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import generics
from .models import Organisation
from .serializers import UserSerializer, OrganisationSerializer


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class OrganisationListView(generics.ListAPIView):
    serializer_class = OrganisationSerializer
    queryset = Organisation.objects.all()
