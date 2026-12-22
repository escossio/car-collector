# Reconhecimento dos avisos e campos do Torque

Implementação acompanhada pelo [chamado #2](https://github.com/escossio/car-collector/issues/2).

## Resultado

O coletor distingue códigos de avaria, códigos pendentes, marcadores de viagem,
temperatura operacional e avisos desconhecidos. Os 26 campos identificados na
pesquisa foram classificados: 22 podem fornecer métricas adicionais quando os
metadados da sessão validam a interpretação; dois custos por distância continuam
com unidade pendente; altitude e direção GPS permanecem privadas.

O painel de diagnóstico fica em `/car/diagnostico`. O painel cotidiano mantém seu
contrato anterior. Recepção de pacotes e horário de aquisição continuam separados.

## Avisos

| Classe do Torque | Interpretação pública |
| --- | --- |
| `PendingFaultLogNotice` | Código pendente informado pelo Torque |
| `FaultLogNotice` | Código de avaria informado pelo Torque |
| `TripNotice` | Marcador de viagem do Torque |
| `OperatingTemperatureNotice` | Temperatura operacional atingida segundo o Torque |
| Outra classe, ausente ou conflitante | Aviso ainda não classificado |

São aceitos os nomes curtos e os nomes completos reconhecidos. Códigos compactos
ou espaçados, como `P0354` e `P 0 3 5 4`, continuam normalizados. Não se infere um
código quando o aviso não contém um identificador válido.

Um `FaultLogNotice` não prova que o código permanece ativo no momento da consulta.
`ecu_dtc_confirmed` permanece `false`: o Car Collector recebeu uma comunicação do
Torque e não fez uma leitura independente do estado da ECU. Um marcador de viagem
não confirma posição da chave nem determina sozinho as janelas de uso do motor.
Avisos repetidos permanecem registros distintos; sua quantidade não é contador
de falhas de combustão. Ausência de avisos não significa ausência de códigos.

A interpretação é aplicada nas consultas sobre os pares originais. Assim,
eventos históricos recebem a classificação atual sem migração ou regravação do
conteúdo recebido. Texto livre, parâmetros arbitrários e classes não reconhecidas
não são reproduzidos nas respostas públicas.

## Campos adicionais

`torque_pid_extensions.py` registra identidade, unidade, origem e limites dos
campos. Consumo, autonomia, CO₂, eficiência volumétrica e categorias de condução
são cálculos ou classificações do aplicativo. Bateria Android não equivale à
tensão do veículo. Os contadores da viagem do Torque não substituem o tempo de
funcionamento informado pela ECU.

- `defaultUnit` compatível é exigido. A preferência `userUnit` não define a unidade
  bruta transmitida e não autoriza uma conversão.
- MPG é preservado sem escolher silenciosamente um tipo de galão.
- O custo da viagem com unidade `cost` não estabelece moeda nem preço real do
  combustível. `ff126d` e `ff126e` permanecem identificados, mas seus valores não
  são publicados nem normalizados enquanto a inconsistência da distância não
  estiver resolvida.
- O PID personalizado `k114` exige os nomes e a unidade da definição local
  auditada. Outra definição, metadados ausentes ou conflitantes retiram essa
  identificação e mantêm os valores privados. O valor recebido já está convertido;
  nenhuma equação de bytes é reaplicada.
- `ff1010` e `ff123b` são localização privada. A contagem agregada de campos de
  localização pode aparecer, mas seus valores ficam fora de campos, amostras,
  análise e exportações diagnósticas.
- Ausência, zero, vazio, NaN e infinito continuam distintos.

Os descritores acrescentam `unit_status` e `interpretation_note`. A resposta de
campos inclui `private_location_pid_count`. Os contratos de ingestão, cursores,
janelas e métricas existentes permanecem preservados.

## Evidência e limites

A cópia anterior à mudança passou por 86 testes Python e 26 verificações Node.
O conjunto integrado passou por 102 testes Python e 28 verificações Node, com
regressões de armazenamento, avisos, metadados, privacidade, janelas, análise e
interface. A suíte também foi executada com o Python 3.13 do ambiente operacional.
O workflow do repositório executa esses contratos, além da compilação sintática.

Validações com o histórico real usam uma cópia consistente do SQLite, criada com
a origem somente para leitura. A comparação conserva métricas existentes,
identificadores e horários; uma assinatura das linhas verifica que as consultas
não reescrevem o histórico. Telemetria real, identificadores, coordenadas,
credenciais e horários de circulação não integram os testes versionados.

O replay de validação comparou 8.812 amostras de seis sessões: as métricas
anteriores foram preservadas e nenhuma linha histórica foi reescrita. A sessão
mais recente forneceu valores válidos para as 22 métricas adicionais. Saúde,
HTML, cobertura, eventos e análise responderam HTTP 200 no ensaio isolado.

Os testes não comprovam a integridade mecânica do carro, a disponibilidade de
PIDs que não foram enviados, nem cobertura de todo tipo de alarme existente no
Torque. Classes futuras desconhecidas continuam preservadas privadamente e
visíveis como avisos ainda não classificados.

## Fontes da identificação

- [Mapeamento auditado dos PIDs](https://github.com/escossio/car-collector/blob/docs/retratos-e-contexto/docs/MAPEAMENTO_PIDS_TORQUE.md).
- [Catálogo local auditado do Torque](https://github.com/escossio/car-collector/blob/docs/retratos-e-contexto/docs/CATALOGO_LOCAL_TORQUE_2026-12-10.md).
- [API oficial de metadados do Torque](https://torque-bhp.com/api/ITorqueService.aidl).

A pesquisa do PR #1 permanece separada; coleta adaptativa e comparação automática
após manutenção não são funcionalidades entregues por esta correção.
