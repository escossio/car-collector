# Mapeamento documental dos PIDs adicionais do Torque

Pesquisa e validação offline em 10 de dezembro de 2026. Complementa a [auditoria dos sinais recebidos](AUDITORIA_SINAIS_TORQUE_2026-12-10.md).

## Resultado e estado de implementação

Na pesquisa documental inicial, foram encontradas correspondências para o significado de 25 dos 26 identificadores pendentes na auditoria. Nove desses significados constam diretamente da lista parcial da wiki oficial, sem contar a entrada divergente de combustível. Os demais são identificados em implementações públicas de coletores e, quando possível, corroborados por relações entre os valores já armazenados. Isso não equivale a 25 unidades confirmadas pelo aplicativo instalado.

O código ativo ainda possui os 26 campos como pendências de interpretação. A consulta posterior ao arquivo de configuração do celular identificou todos os 26 na própria instalação, incluindo a definição personalizada de k114. Os resultados e o snapshot dos 70 itens selecionados estão em [Consulta local do catálogo](CATALOGO_LOCAL_TORQUE_2026-12-10.md). As duas rodadas acrescentam documentação e verificações em leitura; não alteram parser, painel, banco ou serviço. Algumas unidades de transporte e parâmetros de cálculos permanecem contextuais.

Não é necessário obter novas medições do carro para continuar a tradução dos registros existentes. Documentação, relações entre séries preservadas e consulta ao catálogo local do Torque são fontes complementares. A consulta pela API no telefone ainda não foi executada.

## Critério de evidência

- **W:** lista parcial de PIDs na wiki oficial do Torque.
- **C:** catálogo de cmdviegas/torqueapp-data-capture, com nomes e unidades.
- **R:** estrutura de recebimento em Rickedb/torqueprotracker.
- **B:** lista de briancline/torque-satellite, declarada pelo projeto como transcrição dos nomes exibidos no Torque.
- **H:** verificação das relações numéricas no histórico privado, em leitura.
- **L:** [configuração local do Torque](CATALOGO_LOCAL_TORQUE_2026-12-10.md), consultada posteriormente por ADB. Todos os 26 identificadores da tabela constam dessa configuração; a unidade armazenada não prova automaticamente a unidade do upload histórico.

C, R e B são fontes sobre suas próprias implementações e observações, não especificações oficiais do Torque. Concordância entre tabelas não comprova independência de origem. As verificações H dão suporte adicional, mas não substituem a definição de um PID personalizado.

As unidades da tabela são as documentadas ou inferidas, com ressalvas explícitas. Não se deve copiar limites mínimo/máximo de mostradores como limites físicos de saúde do veículo.

## Tabela de correspondências

| Campo recebido | Significado documentado | Unidade e ressalva | Evidência |
| --- | --- | --- | --- |
| kff1010 | Altitude GPS | m em C; W confirma o significado, não a unidade bruta desta instalação | W, C, R, B |
| kff1201 | Consumo instantâneo em milhas por galão | MPG; relação com km/L compatível com galão imperial nesta gravação, sem confirmação por metadado próprio | W, C, R, B, H |
| kff1204 | Distância da viagem calculada pelo Torque | km em C; não confundir com o hodômetro físico | C, R, B |
| kff1205 | Consumo médio da viagem em milhas por galão | MPG; mesma ressalva sobre galão do campo instantâneo | W, C, R, B, H |
| kff1206 | Consumo médio da viagem em quilômetros por litro | km/L | W, C, R, B, H |
| kff1208 | Consumo médio da viagem em litros por 100 quilômetros | L/100 km, corroborado pelo produto com kff1206; W usa uma abreviação ambígua | W, C, R, B, H |
| kff120c | Distância acumulada salva no perfil do Torque | km em C; a igualdade com kff1204 nesta sessão não autoriza fundir os campos | W, C, R, B, H |
| kff1237 | Diferença entre velocidade GPS e OBD | km/h em C; sinal e fórmula exata não confirmados | W, C, R, B |
| kff123b | Direção de deslocamento GPS | graus em C; não é sensor do motor | W, C, R, B |
| kff1258 | Média de CO₂ estimado por distância | g/km; cálculo do aplicativo, sem prova de medição por sensor físico de CO₂ | W, C, R, B |
| kff125c | Custo de combustível da viagem | moeda configurada, ainda não identificada; divergência com W descrita abaixo | C, R, B, H |
| kff1266 | Tempo desde o início da viagem | s; contador de viagem do Torque, distinto do tempo de funcionamento desde a partida da ECU | C, R, B, H |
| kff1267 | Tempo parado durante a viagem | s | C, R, B, H |
| kff1268 | Tempo em movimento durante a viagem | s | C, R, B, H |
| kff1269 | Eficiência volumétrica calculada | %; cálculo, não leitura independente de um sensor de eficiência | C, R, B |
| kff126a | Autonomia estimada | km em C; depende das premissas do aplicativo/perfil; unidade bruta da instalação ainda sem metadado | C, R, B |
| kff126d | Custo instantâneo por distância | moeda por milha ou km; não fixar km automaticamente; não finitos mantidos como inválidos | C, R, B |
| kff126e | Custo médio da viagem por distância | moeda por distância; histórico favorece milha nesta gravação, apesar de C rotular por km | C, R, B, H |
| kff1272 | Velocidade média da viagem incluindo tempo parado | km/h em C; não é média apenas enquanto em movimento | C, R, B |
| kff1296 | Percentual classificado como condução urbana | %; limites de classificação do aplicativo não estabelecidos | C, R, H |
| kff1297 | Percentual classificado como condução em rodovia | %; limites de classificação não estabelecidos | C, R, H |
| kff1298 | Percentual classificado como marcha lenta/parado | %; critério exato de classificação não estabelecido | C, R, H |
| kff129a | Nível de bateria do dispositivo Android | %; pertence ao coletor/telefone, não à carga do motor nem à bateria do carro | C, R |
| kff5201 | Consumo médio de longo prazo em milhas por galão | MPG; relação com kff5202 compatível com galão imperial nesta gravação | C, R, B, H |
| kff5203 | Consumo médio de longo prazo em litros por 100 quilômetros | L/100 km; produto com kff5202 corrobora a escala | C, R, B, H |
| k114 | PID personalizado local: PIDEditor_TESTPID, abreviação O2 Bank 1 Sensor 1 | V; equação A/200 na definição local. Não reaplicar ao upload já convertido nem generalizar a outras instalações | L; definição local confirmada na consulta posterior |

A tabela não demonstra que MAP, pressão de combustível ou outros sinais sem valores recebidos estejam escondidos nesses campos. Não há base para atribuir a eles esses significados.

## Verificações com o histórico já disponível

As verificações foram feitas no SQLite com conexão em modo somente leitura. São relações entre valores presentes na mesma amostra; o resultado é agregado. Coordenadas, identificadores de sessão, horários de circulação, preços configurados e valores individuais não são publicados.

1. **Percentuais de condução:** a soma de kff1296, kff1297 e kff1298 é 100% em 639 amostras, dentro da precisão numérica. Isso é coerente com a distribuição documentada entre três categorias, sem revelar o algoritmo usado para classificá-las.

2. **Tempos da viagem:** kff1266 corresponde aproximadamente à soma de kff1267 e kff1268 nas 639 amostras. O erro absoluto mediano é zero; o máximo é 0,156 s. Atualizações em instantes diferentes são uma explicação possível para a pequena diferença, não uma causa demonstrada.

3. **Consumo e fator 100:** kff1208 × kff1206 e kff5203 × kff5202 resultam em aproximadamente 99,99792, consistentemente nas 639 amostras. O produto confirma a escala aproximada de L/100 km contra km/L, e não L/km. A pequena diferença para 100 é preservada; não foi atribuída a um algoritmo específico.

4. **Tipo de MPG:** a razão entre MPG e km/L é aproximadamente 2,824858757 nos pares instantâneo, de viagem e de longo prazo. O par instantâneo tem 118 comparações com denominador não zero; os demais têm 639. É uma inferência compatível com galão imperial. Não aplicar automaticamente o fator de MPG americano nem extrapolar a inferência para todas as versões e configurações.

5. **Custo versus volume:** kff125c é proporcional a kff1271, identificado previamente como combustível usado em litros, por um fator constante nas 639 amostras. A relação favorece custo de viagem. O fator pode refletir configuração do aplicativo e não comprova preço real de abastecimento ou moeda.

6. **Custo por distância:** kff126e × kff1204 / kff125c tem mediana de aproximadamente 1,609347, em 639 amostras; a razão varia de cerca de 1,5949 a 1,6111. A relação favorece custo por milha quando a distância de viagem está em km. É uma inferência, não confirmação por metadado. Contradiz a adoção automática da unidade por km da tabela C.

7. **Distâncias:** kff1204 e kff120c são iguais nas 639 amostras comparadas. Isso só caracteriza esta gravação; o escopo dos acumuladores pode divergir em outras viagens ou após reinicialização.

8. **PID personalizado:** k114 e kff1214 têm diferença absoluta mediana zero, mas divergência máxima de 0,76 nas 639 amostras. A comparação não comprova identidade de significado, equação ou atualização.

O campo kff126d tem 531 ocorrências não finitas e 108 números finitos. Isso é compatível com situações em que um cálculo de custo por distância se torna indefinido, mas a causa exata não foi demonstrada. Não converter em zero nem transformar automaticamente esse estado em alarme de sensor.

## Divergências entre fontes que impedem importação cega

**Nomes incorretos na tabela JOHLC.** A tabela comunitária consultada associa ff1296, ff1297 e ff1298 a AFR e ff129a a carga absoluta do motor. C e R concordam com percentuais de condução e bateria Android, respectivamente; a soma dos três primeiros é corroborada pelo histórico. A tabela JOHLC não deve ser usada como autoridade para esses campos.

**Combustível na wiki oficial.** W associa ff125b a custo e ff125c a combustível usado. C, R e B associam ff125c a custo e ff1271 a combustível usado. O histórico favorece esta segunda interpretação. Não foi comprovado se a divergência resulta de erro documental ou alteração em alguma versão.

**Unidades de consumo.** W abrevia ff1208 de maneira que pode sugerir litros por quilômetro. Os coletores e a relação numérica indicam litros por 100 quilômetros. A indicação genérica MPG não esclarece o tipo de galão.

**Custo por distância.** C usa uma unidade por km, mas a relação encontrada na instalação favorece milha para kff126e. A consulta posterior L também encontrou R$/km na configuração atual. Isso preserva, em vez de encerrar, o conflito entre unidade configurada e interpretação do upload histórico. Nome conhecido, unidade de apresentação e unidade de transporte são questões distintas.

## Consulta ao catálogo sem depender de uma nova leitura do carro

A API oficial documenta listAllPIDs(), que enumera PIDs ativos ou inativos, e getPIDInformation(), que devolve nome completo, abreviação, unidade bruta, limites e escala. O estado de conexão com a ECU tem consulta separada.

Isso oferece um caminho para consultar o dicionário presente no Torque instalado no telefone, sem solicitar novas medições do veículo. Ainda é necessário validar o comportamento na versão instalada: não se afirma que todos os campos descobertos numa conexão passada estarão disponíveis depois de reiniciar o aplicativo.

A unidade bruta dos números internos do Torque pode diferir da unidade escolhida para exibição. A consulta deve preservar o identificador completo da API, porque múltiplos displays podem compartilhar um PID. Não aplicar novamente fórmulas de bytes OBD a valores que o Torque já calculou.

Para k114, a wiki também orienta consultar a definição em Settings → Manage extended PIDs. A consulta posterior ao arquivo local resolveu a definição: PIDEditor_TESTPID, abreviação O2 Bank 1 Sensor 1, unidade V, equação A/200. A confirmação tem escopo desta instalação. Ela não comprova que k114 seja equivalente a kff1214 em todas as amostras.

## Consequências para a próxima implementação

O mapeamento deve registrar a origem do valor, a fonte da interpretação e a confiança na unidade. Metadados do produtor, quando disponíveis, devem ser confrontados com o catálogo, preservando divergências.

A política de exposição de dados de localização existente também se aplica a altitude e direção GPS. Adicionar um nome ao catálogo não autoriza divulgar esses valores. Bateria do telefone pertence ao contexto de aquisição. Consumos, custos e estimativas não devem ser tratados como medições físicas independentes no diagnóstico do motor.

A validação do parser pode usar o histórico preservado; não é preciso aguardar o carro sair da oficina. Campos sem unidade inequívoca devem conservar essa incerteza de forma explícita. A integração ainda precisa ser implementada e verificada antes de anunciar que os 26 campos, agora identificados na configuração local, já estão tratados em produção.

## Fontes consultadas

- **W — Torque Wiki, PluginDocumentation:** https://wiki.torque-bhp.com/view/PluginDocumentation — página identifica a revisão oldid=611.
- **API oficial:** https://torque-bhp.com/api/ITorqueService.aidl — métodos listAllPIDs, getPIDInformation e isConnectedToECU.
- **C — cmdviegas/torqueapp-data-capture:** https://github.com/cmdviegas/torqueapp-data-capture/blob/main/torqueCodes.json — blob 00306978571a2d5dda99eec90f8dbd069e4fd2bb.
- **R — Rickedb/torqueprotracker:** https://github.com/Rickedb/torqueprotracker/blob/master/v1/api/requests/raw_upload_request.go — blob 56c172b9f113d5b959d2897ed4ebf44629e00b6d.
- **B — briancline/torque-satellite:** https://github.com/briancline/torque-satellite/blob/master/doc/codes.in — blob 93eae5d61647da6314f894b60bac75d2309db8f1.
- **Tabela divergente, consultada para comparação:** https://github.com/JOHLC/Home-Assistant-Torque-OBDII/blob/main/PIDS.md — blob 6f897ce150796d6e22ed4bffc103bd8e8a33de82.

As fontes foram consultadas em 10/12/2026. A presença de uma referência nesta lista não implica endosso integral de suas tabelas.
