# STFT, LTFT e o aviso P0304: reanálise contextual

Análise realizada em 10 de dezembro de 2026 sobre as coletas já armazenadas no Car Collector. Consulta somente leitura, sem mudança no serviço, no banco ou no painel.

## Conclusão

O histórico mostra mudanças na correção de combustível reportada, mas não demonstra correção ativa contínua por feedback nem identifica a causa da falha no cilindro 4. A compensação de longo prazo estava positiva; a de curto prazo ficou em zero durante um trecho que atravessou o aviso e depois passou a valores negativos quando o veículo estava parado.

A hipótese “a ECU estava tentando corrigir o problema” deve ser decomposta: qual correção foi reportada, em que regime, com qual atualização e antes ou depois de qual evidência de falha? Um valor de correção não é, sozinho, uma identificação da peça defeituosa.

## Método

Foram consultadas as tabelas de amostras, valores de PID e avisos do SQLite em modo somente leitura. A análise principal usa o aviso do Torque que informou P0304 pendente durante o trecho em movimento.

Amostras foram ordenadas pelo horário de aquisição. As janelas incluem o limite inicial e excluem o final. Foram considerados registros com aquisição temporal coerente e RPM positivo. Para cada janela, os números abaixo são medianas, não leituras individuais.

O aviso do aplicativo é a referência temporal. Não representa necessariamente o início físico da falha e não equivale ao freeze-frame da ECU. O código foi reportado pelo Torque; nesta rodada não houve leitura independente da ECU.

Os cálculos principais foram conferidos por uma segunda análise em leitura. Horários de circulação, identificadores de sessão, coordenadas e séries brutas permanecem no ambiente privado.

## Comparação em torno do aviso principal

| Janela relativa ao aviso | Registros | STFT | LTFT | Rotação | Velocidade OBD | Temperatura do líquido |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 segundos anteriores | 30 | 0% | +9,375% | 1.120 rpm | 16,5 km/h | 83 °C |
| Primeiros 30 segundos posteriores | 30 | 0% | +10,15625% | 1.084 rpm | 4,5 km/h | 83 °C |
| Entre 60 e 90 segundos posteriores | 30 | −11,71875% | +10,9375% | 871,625 rpm | 0 km/h | 84 °C |

Houve 77 registros consecutivos de STFT igual a zero, abrangendo 75,999 segundos. A sequência começou aproximadamente 53 segundos antes do aviso e terminou aproximadamente 23 segundos depois.

Dentro dessa sequência, a rotação apresentou 75 valores distintos e a sonda anterior apresentou 38. Portanto, o conjunto inteiro de sinais não estava congelado. Isso não comprova, entretanto, a atualização individual do STFT a cada envio nem explica o motivo de seu valor zero.

A passagem de STFT zero para valores negativos, com LTFT ainda positivo, é um fato observável. O significado físico dessa transição exige considerar a mudança de movimento/carga e o estado de controle ausente. Não foi um ensaio de comparação sob condições constantes.

## O que faltou para fechar a interpretação

Nas duas sessões que contêm avisos P0304, não há valores recebidos de:

- k3: estado do sistema de combustível, necessário para distinguir explicitamente malha aberta, malha fechada e seus motivos reportados.
- k10: MAF. A seleção e o recebimento desse sinal ocorreram em uma coleta posterior.

STFT zero não demonstra mistura correta, suspensão do feedback, defeito da sonda ou ausência de compensação aprendida. Lambda comandada e tensão de sonda também não substituem o estado do sistema de combustível.

A mudança do LTFT reportado durante variações de carga e rotação não prova, isoladamente, aprendizado contínuo naquele intervalo. Não se conhece a seleção de células de adaptação da calibração desta ECU. Também não se pode atribuir a mudança ao abastecimento somente pela ordem dos acontecimentos.

Não há, nesta reanálise, contadores de falha por cilindro, comando individual de injetor ou medição de pressão da flauta que permitam demonstrar falta de combustível no cilindro 4 ou corte do seu injetor.

## Qualidade das leituras nos avisos posteriores

Perto de um aviso posterior, foram encontrados 86 registros consecutivos idênticos em dez variáveis, abrangendo 85,001 segundos. Foram comparados rotação, velocidade, STFT, LTFT, carga, temperatura, borboleta relativa, lambda comandada e as duas sondas.

É um forte indício de reutilização de valores no fluxo de aquisição, sem identificação da camada responsável. Esse bloco não deve ser tratado como 86 observações independentes de uma condição constante do motor. Não é o mesmo padrão da sequência de STFT zero do aviso principal, na qual outros sinais variaram.

## Base técnica e alcance das fontes

A [Snap-on Diagnostics](https://www.snapon.com/EN/US/Diagnostics/News-Center/Press-Release-Archive/2024-07-23--Technical_Focus_The_Epic_Quest_For_The_Perfect_Air_to_Fuel_Ratio) explica o sentido dos sinais: correção positiva acrescenta combustível, negativa reduz. É uma descrição do controle, não confirmação independente da composição da mistura.

O [manual Nissan HR16DE, seção EC-35](https://jdmfsm.info/Auto/Japan/Nissan/Versa/N17%20Versa%20Sedan%20%282012-2014%29/2014%20Versa%20N17%20Sedan%20Service%20Manual%20USDM%20%28SM14E1N17U0%29/EC.pdf) descreve STFT, LTFT e condições de suspensão do feedback. É documentação USDM 2014, revisão de abril de 2013; serve como referência do princípio, não como especificação da calibração brasileira flex ou de limiares de tensão deste veículo.

A [Nissan TechNews, Spring 2017, páginas 25–26 e 30](https://automotivetechinfo.com/wp-content/uploads/2017/05/Nissan-TechNews-2017-Spring.pdf) descreve o aprendizado que absorve parte da correção persistente e alerta que uma falha de ignição pode levar a corte de injetor e elevação dos trims do banco. Isso exemplifica por que a correção pode refletir a reação à falha. Não demonstra que o corte ocorreu nesta coleta.

## Implicações para o diagnóstico e para o painel

STFT e LTFT pertencem ao controle de mistura do banco. Eles não identificam individualmente bico, bobina ou compressão do cilindro 4. Correção aprendida positiva junto de correção imediata negativa exige leitura conjunta; não autoriza concluir falta de combustível, cura da falha ou mistura global saudável por uma soma próxima de zero.

O teste sugerido na conversa — comparar marcha lenta e rotação mantida, com motor aquecido e malha fechada confirmada — é diferente de comparar trechos de aceleração e desaceleração da rota. O histórico permite investigar padrões, mas não satisfaz automaticamente todas as condições de um ensaio controlado.

Para os retratos do Car Collector, preservar separadamente o estado observado pelos sensores, a correção reportada pela ECU, a qualidade/frescura da aquisição e o contexto de operação. A reconstrução deste episódio é útil para formular hipóteses; não sustenta diagnóstico automático de componente nem alarme de saúde baseado em STFT zero isoladamente.

Leitura relacionada: [Retratos e contexto](RETRATOS_E_CONTEXTO.md).
