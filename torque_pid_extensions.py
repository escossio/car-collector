"""Reviewed definitions for the 26 additional fields selected in Torque.

Evidence: docs/MAPEAMENTO_PIDS_TORQUE.md and
docs/CATALOGO_LOCAL_TORQUE_2026-12-10.md on docs/retratos-e-contexto.
These declarations describe producer fields, not ECU capability or vehicle
health. All public interpretations require compatible session defaultUnit
metadata. A userUnit display preference is insufficient.

Integration rules:
* PRIVATE_LOCATION_PIDS must never join the public numeric allowlist.
* PRIVATE_VALUE_PIDS have recognized names but unresolved transport units;
  retain presence/quality counts while withholding values and normalized metrics.
* CUSTOM_GUARDS requires every declared name and the default unit to match
  within the session. A PID number alone cannot identify a custom definition.
* UNIT_STATUS is the interpretation's qualifier after metadata validation; it
  does not make absent or conflicting metadata valid.
* No byte equations, currency, gallon or distance conversions are applied here.
"""


# pid: metric identifier, fixed public label, compatible transmitted unit.
EXTENDED_KNOWN = {
    "k114": ("custom_o2_b1s1_voltage", "PID personalizado local · O2 B1S1", "V"),
    "kff1201": ("torque_economy_instant_mpg", "Rendimento instantâneo calculado pelo Torque · MPG", "mpg"),
    "kff1204": ("torque_trip_distance_km", "Distância da viagem calculada pelo Torque", "km"),
    "kff1205": ("torque_economy_trip_mpg", "Rendimento médio da viagem calculado pelo Torque · MPG", "mpg"),
    "kff1206": ("torque_economy_trip_km_l", "Rendimento médio da viagem calculado pelo Torque", "km/L"),
    "kff1208": ("torque_consumption_trip_l_100km", "Consumo médio da viagem calculado pelo Torque", "L/100 km"),
    "kff120c": ("torque_profile_distance_km", "Distância acumulada no perfil do Torque", "km"),
    "kff1237": ("torque_gps_obd_speed_difference_kmh", "Diferença de velocidade GPS/OBD informada pelo Torque", "km/h"),
    "kff1258": ("torque_co2_average_g_km", "CO₂ médio estimado pelo Torque", "g/km"),
    "kff125c": ("torque_trip_fuel_cost", "Custo de combustível da viagem calculado pelo Torque", "cost"),
    "kff1266": ("torque_trip_time_seconds", "Tempo total da viagem informado pelo Torque", "s"),
    "kff1267": ("torque_trip_stopped_seconds", "Tempo parado na viagem informado pelo Torque", "s"),
    "kff1268": ("torque_trip_moving_seconds", "Tempo em movimento na viagem informado pelo Torque", "s"),
    "kff1269": ("torque_volumetric_efficiency_pct", "Eficiência volumétrica calculada pelo Torque", "%"),
    "kff126a": ("torque_range_estimated_km", "Autonomia estimada pelo Torque", "km"),
    "kff126d": (None, "Custo instantâneo por distância · unidade não resolvida", None),
    "kff126e": (None, "Custo médio da viagem por distância · unidade não resolvida", None),
    "kff1272": ("torque_trip_average_speed_kmh", "Velocidade média da viagem incluindo paradas", "km/h"),
    "kff1296": ("torque_city_driving_pct", "Percentual urbano classificado pelo Torque", "%"),
    "kff1297": ("torque_highway_driving_pct", "Percentual rodoviário classificado pelo Torque", "%"),
    "kff1298": ("torque_idle_driving_pct", "Percentual parado/marcha lenta classificado pelo Torque", "%"),
    "kff129a": ("phone_battery_pct", "Bateria do dispositivo Android", "%"),
    "kff5201": ("torque_economy_long_term_mpg", "Rendimento médio de longo prazo calculado pelo Torque · MPG", "mpg"),
    "kff5203": ("torque_consumption_long_term_l_100km", "Consumo médio de longo prazo calculado pelo Torque", "L/100 km"),
}

EXTENDED_SOURCES = {
    pid: ("torque_calculated", "Calculado pelo Torque; não é uma medição física independente")
    for pid in EXTENDED_KNOWN
}
EXTENDED_SOURCES.update({
    "k114": ("custom_pid", "Definição personalizada local; resposta física não validada"),
    "kff129a": ("phone_status", "Bateria do celular informada pelo Torque; não é a tensão do veículo"),
})

EXTENDED_SAFE_UNITS = {
    "mpg": "mpg",
    "l/100km": "L/100 km",
    "l/100 km": "L/100 km",
    "g/km": "g/km",
    "cost": "cost",
    # This is producer metadata only. It must not unblock the two cost fields.
    "r$/km": "R$/km",
}

PRIVATE_LOCATION_FIELDS = {
    "kff1010": ("Altitude GPS", "m"),
    "kff123b": ("Direção de deslocamento GPS", "°"),
}
PRIVATE_LOCATION_PIDS = frozenset(PRIVATE_LOCATION_FIELDS)
PRIVATE_VALUE_PIDS = frozenset({"kff126d", "kff126e"})

CUSTOM_GUARDS = {
    "k114": {
        "default_unit": "V",
        "userfullname": frozenset({"pideditor_testpid"}),
        "usershortname": frozenset({"o2 bank 1 sensor 1"}),
    },
}

_MPG_NOTE = (
    "MPG informado pelo Torque; o tipo de galão não está explícito na unidade. "
    "Valor preservado sem conversão para km/L."
)
_COST_DISTANCE_NOTE = (
    "Nas amostras auditadas, a relação entre custo, distância e custo por "
    "distância divergiu da unidade declarada. Unidade "
    "de transporte não resolvida; valores e métrica normalizada permanecem privados."
)
FIELD_NOTES = {
    "k114": (
        "Definição local do aplicativo, reconhecida pelos nomes e pela unidade "
        "desta sessão. A leitura não comprova, sozinha, o funcionamento correto "
        "da sonda nem representa um segundo sensor independente."
    ),
    "kff1201": _MPG_NOTE,
    "kff1204": "Distância da viagem calculada pelo aplicativo; não é o hodômetro físico.",
    "kff1205": _MPG_NOTE,
    "kff120c": "Acumulador do perfil do Torque; mantido separado da distância desta viagem.",
    "kff1237": "O sinal e a ordem da subtração entre GPS e OBD não foram confirmados.",
    "kff1258": "Estimativa do aplicativo; não comprova medição por um sensor de CO₂.",
    "kff125c": "Unidade recebida: cost. Moeda e preço real do abastecimento não confirmados.",
    "kff1266": "Contador da viagem no Torque; distinto do tempo desde a partida da ECU.",
    "kff1269": "Estimativa calculada; os limites do mostrador não são limites de saúde do motor.",
    "kff126a": "Autonomia estimada a partir das premissas do aplicativo/perfil.",
    "kff126d": _COST_DISTANCE_NOTE,
    "kff126e": _COST_DISTANCE_NOTE,
    "kff1272": "A média inclui o tempo parado; não representa somente a condução em movimento.",
    "kff1296": "Categoria calculada pelo Torque; limiares de classificação não estabelecidos.",
    "kff1297": "Categoria calculada pelo Torque; limiares de classificação não estabelecidos.",
    "kff1298": "Categoria calculada pelo Torque; critério exato de marcha lenta/parada não estabelecido.",
    "kff129a": "Nível da bateria do telefone; não é carga do motor nem tensão da bateria do carro.",
    "kff5201": _MPG_NOTE,
}

UNIT_STATUS = {pid: "reported_unit" for pid in EXTENDED_KNOWN}
UNIT_STATUS.update({
    "kff1201": "gallon_unspecified",
    "kff1205": "gallon_unspecified",
    "kff5201": "gallon_unspecified",
    "kff125c": "currency_unspecified",
    "kff126d": "unit_ambiguous",
    "kff126e": "unit_ambiguous",
})
