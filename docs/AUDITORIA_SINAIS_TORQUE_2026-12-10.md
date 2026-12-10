# Auditoria dos sinais recebidos do Torque

Verificação em 10 de dezembro de 2026. A análise considera o banco de recepção e o código ativo do Car Collector. Os horários de circulação, identificadores de sessão, coordenadas e valores brutos permanecem no ambiente privado.

## Resultado

A interpretação dos campos recebidos está incompleta. Todos os campos de PID encontrados nas requisições da última sessão foram localizados na estrutura de armazenamento, com as mesmas contagens de ocorrência. Dos 33 campos que surgiram nessa sessão após a ampliação da seleção, sete já produzem métricas interpretadas e 26 ainda não geram métricas interpretadas no código ativo. O levantamento documental posterior descrito abaixo não modifica esse estado de implementação.

Foram comparadas 2.713 requisições da última sessão com seus registros de PID. A sessão contém 2.710 amostras. A conferência não encontrou campos de PID perdidos entre essas requisições e o índice de valores nem divergência nas ocorrências. Isso valida a persistência do que chegou ao servidor. Não mede eventual perda anterior ao recebimento.

## Campos acrescentados que já são utilizados

| Campo recebido | Interpretação atual | Quantidade de amostras |
| --- | --- | ---: |
| k10 | Massa de ar MAF, em g/s | 639 |
| k11 | Posição absoluta da borboleta, em % | 639 |
| k1f | Tempo de funcionamento desde a partida, em segundos | 639 |
| k21 | Distância percorrida com a luz de avaria ligada, em km | 639 |
| k31 | Distância desde a limpeza dos códigos, em km | 639 |
| k47 | Posição absoluta B da borboleta, em % | 639 |
| kff1238 | Tensão informada pelo adaptador OBD, em V | 639 |

Os dois contadores de distância são históricos. Seus valores não determinam o estado atual da luz. A posição B se refere à borboleta. A tensão do adaptador é distinta da tensão reportada pelo módulo de controle.

## Pendências de interpretação

Os seguintes identificadores chegaram com valores, mas não possuem uma métrica validada no código ativo.

| Grupo de códigos | Identificadores pendentes |
| --- | --- |
| Outros | k114, kff1010 |
| ff12 inicial | kff1201, kff1204, kff1205, kff1206, kff1208, kff120c |
| ff123 e ff125 | kff1237, kff123b, kff1258, kff125c |
| ff126 | kff1266, kff1267, kff1268, kff1269, kff126a, kff126d, kff126e |
| ff127 e ff129 | kff1272, kff1296, kff1297, kff1298, kff129a |
| ff52 | kff5201, kff5203 |

Nenhum dos 26 possui metadados de nome ou unidade nas quatro sessões disponíveis. Os três conjuntos de metadados existentes pertencem ao início de suas respectivas sessões. Na última sessão, os novos campos apareceram depois do conjunto de metadados recebido.

Todos os pendentes aparecem em 639 amostras, exceto kff1269, presente em 559. O campo kff126d contém 531 ocorrências não finitas e 108 valores numéricos finitos. O armazenamento original conserva essas entradas e o índice não as transforma em zero. Essa observação, isoladamente, não caracteriza uma falha de sensor ou do veículo.

A existência de um valor numérico não basta para estabelecer seu significado. Os PIDs internos podem representar medidas, dados do telefone, cálculos ou estimativas do Torque. Identificar a origem e a unidade original precede o uso diagnóstico.

O fechamento dessas pendências requer estabelecer o significado dos IDs e suas unidades originais. Além dos metadados do aplicativo, a documentação do autor, implementações públicas verificadas e relações entre as séries históricas podem fornecer essa correspondência, sem depender de uma nova coleta no carro. A pesquisa documental complementar encontrou referências para o significado de 25 dos 26 campos. Depois, a [consulta à configuração local do Torque](CATALOGO_LOCAL_TORQUE_2026-12-10.md) identificou os 26, incluindo a definição personalizada de k114 em volts com equação A/200. Algumas unidades do upload histórico ainda exigem confirmação. O [mapeamento documental dos PIDs](MAPEAMENTO_PIDS_TORQUE.md) registra as fontes, as divergências e as verificações offline. Essa documentação não altera a cobertura do código ativo descrita nesta auditoria. Depois da validação e integração, será possível interpretar o histórico preservado respeitando a versão e a unidade do produtor. Não é necessário substituir retroativamente valores ausentes.

## Cobertura da última sessão

| Categoria | Quantidade de campos |
| --- | ---: |
| PIDs com registros no armazenamento | 68 |
| Campos de localização separados da análise diagnóstica pública | 4 |
| Campos recebidos considerados na tabela diagnóstica | 64 |
| Com interpretação válida e valores recebidos | 38 |
| Recebidos e ainda sem interpretação | 26 |
| Entradas adicionais com metadados, sem valores recebidos | 5 |

As cinco entradas adicionais são k15, k33, k3c, k3e e kb. Incluem MAP e pressão barométrica. Ter nome na configuração ou metadados no servidor não demonstra a chegada de valores. O estado do sistema de combustível k3 também não apareceu com valores na última sessão.

A quantidade de campos não corresponde à quantidade de sensores físicos. Parte dos valores é calculada pelo aplicativo, como consumo, potência estimada e combustível restante estimado.

## Uso no painel

O catálogo ativo contém 47 PIDs. O backend de análise e a interface possuem conjuntos correspondentes de 47 métricas possíveis, incluindo interpretações condicionadas aos metadados. A lista de métricas suportadas é maior que a lista efetivamente recebida nesta sessão.

Os campos normalizados podem aparecer na tabela, no snapshot, na exportação e nas estatísticas da sessão ou janela. A análise gráfica possui até 16 séries em dez gráficos, conforme a cobertura. O tempo desde a partida também participa da segmentação dos usos do motor.

A comparação automática atual alinha leituras com avisos e calcula estatísticas antes e depois. Possui observações específicas sobre lacunas, rotação zero, trechos de correção STFT zero e outras limitações. A interpretação contextual ampla dos retratos continua sendo uma proposta documentada em [Retratos e contexto](RETRATOS_E_CONTEXTO.md).

O estado do sistema de combustível, se vier a ser recebido, tem campo numérico previsto no catálogo. Ainda falta traduzir seus códigos para os estados textuais correspondentes. Esse campo não é incluído em estatísticas como média ou mediana.

## Escopo da verificação

Esta rodada foi de leitura e documentação. Não houve mudança no parser, no painel, na configuração do Torque ou no serviço. A coleta mais recente disponível permaneceu a mesma durante a auditoria. O registro de uma configuração no aplicativo não foi tomado como prova de envio posterior.
