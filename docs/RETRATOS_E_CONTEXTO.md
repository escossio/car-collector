# Retratos de 30 segundos e contexto de funcionamento

**Registro de decisão e hipótese de pesquisa · 10 de dezembro de 2026**

> A informação é baseada no contexto.

O Car Collector deve preservar o que o veículo mostrou, inclusive durante uma falha. Um trecho com incidente pode ser a melhor evidência para entender em que condições o problema aparece. A aptidão de uma leitura para representar funcionamento saudável é uma questão separada.

Esta proposta documenta o método a avaliar. Ela não altera a coleta, o painel ou os critérios de diagnóstico em produção.

## O que queremos descobrir

Em que circunstâncias o mesmo motor apresenta respostas diferentes? Quando a diferença acompanha uma mudança de carga conhecida? O que se repete perto de um incidente, mesmo depois de comparar situações equivalentes?

Um retrato descreve o funcionamento durante um intervalo. Vários retratos permitem estudar recorrência, transições e tendências. Para afirmar que um padrão antecipa um incidente, precisamos testar essa hipótese em outros percursos.

## Como construir o retrato

1. Dentro de cada uso do motor, ordenar as leituras pelo horário de aquisição. Preservar também o horário de recebimento. Começar com intervalos consecutivos de 30 segundos, incluindo o instante inicial e excluindo o final. Conservar trechos incompletos com indicação de cobertura. Evitar juntar leituras separadas por uma nova partida ou uma interrupção da coleta.
2. Incluir as leituras de sensores disponíveis e com unidade conhecida, por exemplo rotação, velocidade OBD, massa de ar (MAF), posição medida da borboleta, temperaturas e tensão. Registrar a origem de cada sinal. O OBD entrega valores reportados pelo módulo, que podem ter sido processados.
3. Por sinal, guardar quantidade de registros válidos, lacunas, cadência observada, média, mediana, extremos, dispersão e tendência. Tratar ausência, valor zero e conflito de unidade separadamente. Preservar a série original em armazenamento privado. Trinta pacotes podem conter valores reutilizados pelo aplicativo.
4. Examinar como os sinais variam em conjunto e em que ordem. Só estimar atrasos quando a frequência e a sincronização permitirem. As médias podem esconder uma oscilação ou uma mudança de regime. Marcar transições e preservar os dois lados.
5. Separar o retrato dos sensores das ações e estimativas da central (ECU), como correções de combustível de curto e longo prazo, carga calculada e mistura comandada. Essa segunda camada permite estudar compensações. Um resultado estável pode exigir esforços diferentes do controle.

## O contexto muda a interpretação

Um carro a zero km/h pode estar com o motor desligado, com a ignição ligada ou em marcha lenta. Confirmar rotação e disponibilidade da leitura antes de comparar. Em marcha lenta, considerar aquecimento, temperatura do ar admitido, transmissão, cargas elétricas, ventoinha e compressor do ar-condicionado. Em movimento, distinguir aceleração, velocidade sustentada, desaceleração e retomada. Abastecimentos, reparos e mudanças na coleta também podem alterar a comparação.

Registrar para cada condição o valor, a fonte, o intervalo de validade e se foi observada, relatada, inferida ou permanece desconhecida. Um contexto desconhecido reduz o alcance da conclusão. O retrato continua disponível para análise.

### Exemplo do compressor

Com o veículo parado e o motor ligado e aquecido, um compressor que passa a exigir torque pode levar a uma abertura maior da borboleta e a um aumento da massa de ar, com a rotação próxima do alvo. Cada estado pode ter sua própria faixa habitual. Distinguir o pedido no painel, o comando da central e a carga efetivamente aplicada pelo compressor.

Na comparação exploratória de dois retratos de 30 segundos, os dois com o veículo parado, a rotação média diferiu em menos de 1 rpm e o MAF médio aumentou cerca de 18%. A menor leitura de MAF do segundo trecho superou a maior do primeiro. A borboleta também indicou maior abertura. Houve mudança sustentada entre as duas faixas observadas. O estado do compressor ficou desconhecido. Esse percentual descreve o exemplo e não define limite de alarme.

**Hipótese verificável.** Em condições semelhantes, o MAF sobe de forma repetível quando o compressor passa a consumir potência e se aproxima da faixa anterior quando essa carga sai. Para testar, comparar ciclos com indicação independente do estado efetivo do compressor, preservando a transição e observando outras cargas. Verificar também quantas vezes a mesma mudança ocorre com ele inativo. Usar o aumento do MAF para deduzir o acionamento e depois explicar o próprio aumento com essa dedução seria um raciocínio circular.

## Como aprender com o incidente

A qualidade da medição, a condição do veículo e a interpretação do evento são dimensões distintas. Um sensor pode registrar com precisão uma condição anormal. Também pode haver leitura incoerente, falha de transmissão ou um defeito no próprio sensor. O registro original e os motivos de qualquer restrição de uso precisam permanecer disponíveis.

| Informação | Como usar |
| --- | --- |
| Retrato dos sensores | Descrever o que foi observado, sem incluir códigos, avisos ou contadores ligados à luz de avaria no cálculo. |
| Contexto | Escolher situações comparáveis e mostrar o que ficou desconhecido. Não condicionar a seleção ao próprio sinal que se deseja investigar. |
| Resposta da ECU | Investigar ajustes de controle separadamente, quando disponíveis e interpretáveis naquele regime. |
| Incidente | Vincular posteriormente o relato do condutor, aviso do aplicativo, código pendente ou confirmado e evidência de oficina. Preservar origem e horário de cada um. |
| Referência | Distinguir comportamento habitual, expectativa técnica e condição saudável verificada. Um mesmo veículo pode fornecer exemplos com e sem incidente em momentos diferentes. |

Usar o horário do aviso como ponto de referência. O início físico do problema pode ser anterior. Reconstruir os 30 segundos anteriores e posteriores ao aviso, além dos retratos consecutivos da sessão. Para pesquisar antecipação, usar exclusivamente dados que já estariam disponíveis no momento da previsão. Separar a descrição retrospectiva desse teste prospectivo.

Um aviso de falha de combustão no cilindro 4 (P0304) ilustra a distinção. Na coleta que continha o aviso pendente, o MAF ainda não era transmitido. Há sinais disponíveis para estudar aquele trecho, como rotação, velocidade e posição relativa da borboleta. Uma coleta posterior com MAF permite investigar outras perguntas. Não preencher retroativamente a lacuna nem atribuir ao compressor ou a uma peça a causa do aviso.

## Como avaliar se uma associação se sustenta

- Para cada contexto, contar ocorrências do padrão com e sem aviso, e avisos com e sem o padrão. Registrar à parte os trechos sem cobertura suficiente. Ausência de aviso observado não certifica saúde.
- Comparar a proporção de incidentes após o padrão com a proporção sem o padrão no mesmo contexto. Definir previamente o horizonte temporal, considerar a quantidade de oportunidades e agrupar repetições do mesmo aviso. Um caso isolado gera uma hipótese.
- Resguardar percursos inteiros posteriores para validação. Evitar que retratos vizinhos do mesmo episódio sirvam simultaneamente para descobrir e confirmar uma regra. Medir falsos alarmes por hora observada, episódios detectados, episódios perdidos e antecedência em relação ao aviso.
- Confrontar intervalos equivalentes antes e depois de uma intervenção documentada. Registrar outras mudanças simultâneas. Investigar explicações concorrentes antes de atribuir causalidade.

A primeira saída útil para o painel deve responder o que mudou, em que condição, em quantos episódios, em comparação com qual referência e com quais lacunas. Uma nota global de saúde exigiria validação própria.

## Critérios para uma futura implementação

- Remover os avisos da entrada de um teste mantém idênticos os retratos dos sensores e altera apenas os vínculos com incidentes.
- Uma leitura válida continua disponível mesmo quando coincide com uma falha. Um PID ausente não vira zero.
- Contexto de compressor desconhecido permanece desconhecido quando a única pista é o MAF.
- Uma mudança de regime dentro do intervalo fica visível. A comparação permite retornar às amostras originais em ambiente autorizado.
- Pode-se revisar o rótulo após um diagnóstico ou reparo sem reescrever as medições.
- O registro público contém método e conclusões agregadas. Dados brutos, localização, horários de circulação e identificadores permanecem fora do Git.

## Decisões da ECU e mudanças após abastecimento

**Hipótese de pesquisa · 10 de dezembro de 2026.** Para uma configuração específica de veículo, é possível explicar parte das respostas da central combinando a estratégia documentada, as condições atuais, o histórico recente e os ajustes que a ECU aprendeu. A questão é saber se uma variação persiste depois da adaptação esperada e sob quais condições ela volta a ocorrer.

### Identificação e alcance de uma regra

O catálogo de regras deve distinguir mercado, ano-modelo, motor, combustível, transmissão, família OBD e identificação da calibração (CALID). Vincular cada regra à publicação, revisão, seção e aplicabilidade. Manter a identificação individual do veículo em ambiente privado. Preservar a versão anterior do perfil ao registrar uma mudança de software.

Separar a ação de controle (por exemplo, corrigir a mistura) do teste de diagnóstico (avaliar se uma condição caracteriza falha) e da decisão de avisar o condutor. Para cada monitor, documentar o que for conhecido.

| Pergunta | Evidência a buscar |
| --- | --- |
| O que habilita ou suspende o teste? | Temperatura, carga, rotação, estado de controle da mistura, aprendizagem ou outras condições previstas na fonte. |
| O que a ECU mede e em qual intervalo? | Sinal interno, valor de referência, tolerância, persistência, revoluções ou ciclos de condução. |
| O que conseguimos observar? | Sinal disponível no veículo, frequência, unidade, valor efetivo ou substituído, cobertura no aplicativo e no coletor. |
| Qual foi o resultado? | Resultado do monitor, código pendente ou confirmado, quadro instantâneo da ECU e indicação da luz, cada um com origem independente. |
| Qual é o grau de confirmação? | Regra documentada para a aplicação, referência de outra versão, inferência observacional ou informação indisponível. |

Tratar separadamente as condições aparentemente atendidas, a execução comprovada do teste e o resultado efetivamente recebido. Um indicador de prontidão não demonstra que o monitor esteve ativo em cada instante do retrato. Se faltar evidência, mostrar estado desconhecido. Não transformar silêncio do aplicativo em aprovação da ECU.

### Referências para a pesquisa

- [Ibama, IN 24/2009, art. 8º e Anexo V](https://www.ibama.gov.br/sophia/cnia/legislacao/IBAMA/IN0024-310809.PDF#page=4). O modelo da época para certificação OBDBr-2 relaciona família, calibração, princípios de detecção, serviços, parâmetros, testes e critérios de diagnóstico. A tabela preenchida na norma é exemplificativa. A ficha específica da calibração do Versa flex brasileiro ainda precisa ser localizada.
- [Anexo II, item 2.3.7](https://www.ibama.gov.br/sophia/cnia/legislacao/IBAMA/IN0024-310809.PDF#page=2). A norma admitia interrupção temporária de diagnósticos durante o reconhecimento do combustível, inclusive falha de combustão, sondas e catalisador. Confirmar a estratégia de cada aplicação antes de atribuir uma inibição ao veículo.
- [Nissan Brasil, Versa 2013, seção 9-3](https://www.nissan.com.br/content/dam/Nissan/br/manuais/Versa/2013/MP_Versa_-_web_sbsre6a87c1940eb778e4dcea121c513eea33f7610496ef4175a.pdf#page=226). Há adaptação quando muda a proporção de etanol e gasolina. A orientação de distância no manual do proprietário não fornece um instante exato de fim de aprendizagem para o algoritmo.
- [Ford, operação do OBD de 2012, p. 63](https://www.fordservicecontent.com/ford_content/catalog/motorcraft/OBDSM1202.pdf#page=63). Exemplo de estratégia flex que distingue abastecimento, consumo do combustível remanescente na linha e aprendizagem. O documento explica como o controlador usa a correção de curto prazo em malha fechada e suspende temporariamente algumas funções. Aplicabilidade restrita à estratégia descrita.
- [GM, matriz de aplicação de 2012](https://gsi.ext.gm.com/gmspo/mode6/pdf/2012/2012_OBD_GROUP_SUMMARY.pdf) e [diagnóstico do grupo 02](https://gsi.ext.gm.com/gmspo/mode6/pdf/2012/12OBDG02%20Engine%20Diagnostics.pdf#page=168). Exemplos de seleção da documentação por conjunto mecânico e tabelas de monitoramento dependentes de rotação e carga.
- [Nissan, Versa Sedan 2017, EC-91](https://www.nissan-techinfo.com/refgh0v/gom/SM17SM0N17X0/EC.pdf#page=91) e [EC-221](https://www.nissan-techinfo.com/refgh0v/gom/SM17SM0N17X0/EC.pdf#page=221). A documentação descreve contagens de falha de combustão e janelas em revoluções do virabrequim. Verificar por leitura os testes realmente suportados no Serviço 06 da aplicação brasileira. Não importar contadores, janelas ou limites de outro ano.
- [ANP, esclarecimentos sobre qualidade dos combustíveis](https://www.gov.br/anp/pt-br/canais_atendimento/imprensa/anp-esclarece). Alguns desvios exigem análise de amostra em laboratório. Telemetria do motor por si só não identifica contaminantes ou atribui responsabilidade a um estabelecimento.

**Como procurar a ficha brasileira.** Consultar a documentação da montadora para a aplicação exata ou solicitar ao [SIC do Ibama](https://www.gov.br/ibama/pt-br/acesso-a-informacao/servico-de-informacao-ao-cidadao-sic/como-fazer-um-pedido-de-acesso-a-informacao) as partes de acesso público da documentação de certificação. Texto sugerido, sem identificação pessoal ou veicular individual, para completar em canal privado.

> Solicito a identificação da família OBD e, se disponíveis, as partes públicas do Anexo V da IN Ibama 24/2009 relativas ao Nissan Versa 1.6 flex, motor HR16DE, na configuração de ano-modelo, transmissão e calibração indicada no pedido. Tenho interesse nos itens 4 a 6, em especial nas condições de habilitação e suspensão da detecção de falhas de combustão após abastecimento, nos resultados por cilindro e nos identificadores dos testes suportados. Se houver restrição parcial, solicito o conteúdo acessível ou indicação de publicação equivalente.

### Avaliação após abastecimento

1. **Marcar o evento.** Registrar horário ou intervalo de incerteza, fonte, tipo e volume adicionado, combustível anterior e saldo estimado quando conhecidos. Diferenciar comprovante, declaração do condutor e inferência por nível. Uma parada no posto, sozinha, não confirma abastecimento.
2. **Estabelecer a situação anterior.** Verificar se o sintoma já existia e se estava se agravando. Selecionar retratos comparáveis com os mesmos sinais válidos, motor aquecido em condições equivalentes, carga, marcha, acessórios e regime de mistura compatíveis. Marcar manutenção, reinício da ECU, limpeza de códigos e troca de sensores.
3. **Preservar a transição.** Diferenciar o instante da compra, a possível chegada da nova mistura ao motor e a estabilização observada. Usar evidência independente de aprendizagem quando existir. Se não existir, registrar incerteza. Uma janela com a luz piscando ou sinais de risco mantém sua prioridade de segurança durante qualquer adaptação.
4. **Comparar o período posterior.** Acompanhar a mudança na relação entre ar, rotação e borboleta. Em separado, examinar a correção de mistura em regimes adequados e, quando suportadas, as contagens por cilindro. Evitar combinar contagens cumulativas de ciclos distintos como se fossem eventos novos. Procurar persistência em outros usos, reversão e mudanças equivalentes após abastecimentos anteriores.
5. **Usar contraexemplos.** Comparar também paradas e novas partidas sem abastecimento, trocas legítimas de composição do combustível e trechos equivalentes anteriores ao incidente. Um desvio concentrado em um cilindro que já falhava favorece investigar a sensibilidade local. Um desvio em vários cilindros abre hipóteses compartilhadas. Ambos são indícios sujeitos a outras explicações.

Uma saída como a seguinte exigiria medições e uma contagem das comparações que a sustentam.

> Mudança persistente observada após abastecimento em condições semelhantes de uso. A correção de mistura mudou e a irregularidade aumentou. A fase de adaptação não foi confirmada. A causa permanece em investigação.

Se faltar cobertura para sustentar a mudança, informar quais sinais faltam e limitar a conclusão. Nas duas coletas examinadas, o estado da malha, o nível do tanque e o teor de etanol não apareceram nos parâmetros padronizados verificados. A falta de um campo no envio não determina o suporte da ECU.

### Medida de antecedência

Conservar o retrato de 30 segundos e os resultados internos da ECU em trilhas distintas. Guardar o quadro instantâneo de parâmetros da ECU (freeze frame) antes de limpar códigos, se disponível. Uma amostra do aplicativo próxima ao aviso tem outra origem. Uma leitura de RPM por segundo não contém os intervalos de tempo entre dentes do virabrequim.

Avaliar separadamente a detecção de mudança no comportamento, a antecipação de um aviso e a previsão de defeito posteriormente confirmado. Para alegar antecedência, comparar apenas dados já disponíveis no instante da análise com eventos futuros, medir o atraso de aquisição e de transporte e validar em outras viagens. Dividir treino e avaliação por viagem e abastecimento. Não contar dezenas de retratos sobrepostos de um tanque como dezenas de abastecimentos independentes.

### Verificações para o protótipo

- Uma fonte de outro mercado ou ano não habilita automaticamente uma regra da ECU local.
- Ausência de aviso com monitor desconhecido não recebe o rótulo de aprovação.
- Simular mudança de mistura que se estabiliza, desvio persistente, sintoma anterior e perda de sinal. As quatro respostas devem ser distinguíveis.
- Retirar o marcador de abastecimento deve preservar as medições e a detecção de uma mudança física. A associação temporal com o abastecimento deixa de ser justificável.
- Excluir avisos futuros, resultados posteriores de oficina e contadores relacionados ao próprio código das entradas do teste de antecipação.

## Continuidade da investigação

Ao registrar cada nova hipótese, incluir observação, contexto conhecido e ausente, explicações concorrentes, teste que poderia refutá-la e resultado. Distinguir alterações de interpretação de alterações de software.

Leitura relacionada — [Anomaly Detection for Vehicle Diagnostics Based on OBD Snapshots With Cause Investigation](https://publikationen.bibliothek.kit.edu/1000190625), IEEE Access, 2026. O estudo explora anomalias em dados OBD e usa anomalias sintéticas na avaliação. A utilidade dos intervalos de 30 segundos e a detecção de falhas reais neste projeto ainda precisam de validação específica.

## Reanálise das correções de combustível

A [reanálise de STFT e LTFT ao redor do aviso P0304](ANALISE_STFT_LTFT_2026-12-10.md) registra as medianas por contexto, a sequência de STFT zero, a ausência do estado de malha e de MAF naquela coleta e a repetição de valores em um trecho posterior. Ela distingue a correção reportada da comprovação de sua causa e não modifica os critérios do painel.

## Informação de falha por cilindro

A [investigação do sinal do virabrequim e dos resultados do Mode $06](FALHAS_POR_CILINDRO_E_MODE06.md) prioriza verificar o que a própria ECU disponibiliza sobre cada cilindro. O documento separa sinal bruto, RPM, contagens e contexto; registra identificadores de uma referência Nissan e a necessidade de confirmar suporte no veículo brasileiro. A proposta preserva os retratos de sensores e distingue antecipar um aviso de antecipar a detecção interna da ECU.

## Resultado observado após manutenção

A [proposta de comparação após oficina](COMPARACAO_APOS_MANUTENCAO.md) registra o objetivo de informar ao proprietário, em linguagem simples, o que melhorou e o que ainda precisa ser reavaliado. Preserva o período defeituoso como referência válida, distingue o histórico habitual do estado saudável comprovado e exige comparação por condições e cobertura. Essa conclusão automática ainda precisa ser desenvolvida e validada.

## Extensão da coleta por scripts do Torque

A [pesquisa sobre CoreScripts e a API de scripting](SCRIPTING_TORQUE_E_COLETA.md) registra uma possibilidade de observar eventos, criar sensores derivados e investigar consultas OBD dentro do aplicativo. O documento separa essas capacidades do transporte ao endpoint e do suporte da ECU, descreve o ciclo de vida do template recebido e registra o problema de compatibilidade relatado na versão auditada. A execução e a integração continuam pendentes de validação.

## Aquisição orientada pela investigação

A [proposta de coleta adaptativa por contexto](COLETA_ADAPTATIVA_POR_CONTEXTO.md) descreve como uma pergunta do proprietário ou uma mudança observada poderia redistribuir as consultas dentro da capacidade disponível. Preserva sinais de contexto, hipóteses concorrentes e a comparabilidade antes/depois, e distingue uma política desejada do controle efetivamente disponível no Torque. A utilidade e a execução dessa arquitetura ainda precisam ser validadas.
