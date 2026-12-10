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

## Continuidade da investigação

Ao registrar cada nova hipótese, incluir observação, contexto conhecido e ausente, explicações concorrentes, teste que poderia refutá-la e resultado. Distinguir alterações de interpretação de alterações de software.

Leitura relacionada — [Anomaly Detection for Vehicle Diagnostics Based on OBD Snapshots With Cause Investigation](https://publikationen.bibliothek.kit.edu/1000190625), IEEE Access, 2026. O estudo explora anomalias em dados OBD e usa anomalias sintéticas na avaliação. A utilidade dos intervalos de 30 segundos e a detecção de falhas reais neste projeto ainda precisam de validação específica.
