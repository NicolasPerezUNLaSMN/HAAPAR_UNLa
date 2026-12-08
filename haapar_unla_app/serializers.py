from rest_framework import serializers

from .models import Tema, Variable


class TemaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tema
        fields = "__all__"
        read_only_fields = ("user", "activo", "colaboradores")


class VariableSerializer(serializers.ModelSerializer):
    class Meta:
        model = Variable
        fields = "__all__"
