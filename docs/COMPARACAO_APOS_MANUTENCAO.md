# Comparação do comportamento após manutenção

Proposta discutida em 10/12/2026, America/Fortaleza. Este documento registra a necessidade do proprietário e os critérios de investigação. Não descreve uma funcionalidade de comparação após oficina já implementada.

## Objetivo para o proprietário

Responder em linguagem simples se o comportamento monitorado melhorou após a oficina, mesmo quando o proprietário não conhece mecânica ou não recebeu a descrição do serviço. A conclusão deve indicar o que mudou, em quais condições e o que ainda não foi reavaliado.

Não é necessário identificar a peça substituída para observar melhora. Atribuir a melhora exclusivamente ao serviço ou afirmar reparo definitivo exige evidência adicional.

## Estado verificado do projeto

A leitura dos módulos em operação `trip_windows.py`, `diagnostic_analysis.py`, da interface e dos documentos `CORRELACAO_AUTOMATICA.md` e `JANELAS_DE_USO.md` confirmou a organização por janelas de uso, estatísticas e comparação de 30 segundos antes e depois de avisos. A comparação do evento calcula diferenças de medianas; não as classifica automaticamente como melhora ou piora mecânica.

A etapa de selecionar períodos separados por manutenção, parear condições e produzir uma conclusão sobre a evolução após o serviço ainda precisa ser desenvolvida e validada. A coleta existente fornece parte da base, cuja cobertura precisa ser examinada para cada comparação.

## Três períodos com funções distintas

1. **Antes do problema, quando registrado:** comportamento habitual do próprio veículo, sem presumir que todo esse período era mecanicamente saudável.
2. **Com o problema, antes da oficina:** referência válida e necessária para medir mudança em relação ao estado defeituoso.
3. **Depois da oficina:** período a comparar com os anteriores.

Se não existir o primeiro período, ainda é possível avaliar melhora relativa ao segundo. Não se pode afirmar retorno a um funcionamento anterior que não foi registrado. A coleta durante a falha deve ser preservada.

## Interação proposta

O proprietário marca que o carro voltou da oficina. A descrição do serviço pode ficar como não informada. O sistema procura, no uso normal, trechos anteriores e posteriores com condições comparáveis: temperatura, faixa de rotação e carga, situação parado/em movimento e demais fatores conhecidos. Ar-condicionado, combustível, intervenções e alterações de coleta devem ser considerados quando houver informação.

O pareamento deve depender da pergunta: não se deve exigir igualdade do próprio indicador cuja mudança está sendo avaliada. Por exemplo, fixar a carga calculada pode esconder uma mudança de carga que seria o resultado de interesse; as variáveis de comparação precisam ser justificadas para cada análise.

O resultado deve separar aspectos avaliados e pendentes. Estados candidatos: melhora observada, resultado misto, sem mudança relevante, piora observada e comparação ainda insuficiente. Esses estados são propostas de apresentação, não limiares já validados.

Exemplo fictício de mensagem:

> Melhora observada na marcha lenta após a oficina: houve menos oscilação de rotação em condições comparáveis. A alteração que aparecia em movimento ainda não foi reavaliada, porque faltam registros nessa condição.

O usuário recebe a conclusão primeiro e pode consultar as evidências depois. Não precisa interpretar cada PID para compreender o resultado. A mensagem deve trazer o período observado e a cobertura que sustentam sua conclusão, evitando uma nota única que esconda aspectos ainda desconhecidos.

## Critérios que precisam ser validados

- Uma mudança de número não equivale automaticamente a melhora. Cada interpretação precisa considerar o regime e o significado do indicador; MAF, RPM, carga e oscilação de sonda não têm uma direção universal de saúde.
- Comparar apenas sinais válidos presentes dos dois lados. Na investigação existente, MAF chegou depois das sessões com P0304; isso impede afirmar sua melhora retrospectiva nesses episódios.
- Separar dados repetidos ou antigos de estabilidade física do motor. A [reanálise de STFT e LTFT](ANALISE_STFT_LTFT_2026-12-10.md) registrou trechos repetidos e STFT zero sem estado de malha disponível.
- Ausência de código após limpeza não comprova reparo. O apagamento pode remover resultados diagnósticos e reiniciar monitores, conforme o [manual oficial Snap-on](https://www.snapon.com/DiagnosticsManuals/SOLUS%20Legend_NA/Content/Common/OBD/OBDII%20Service%20Modes.htm). Marcar esse contexto, sem presumir que toda limpeza reinicie todas as adaptações.
- Avaliar se as condições associadas à queixa voltaram a ocorrer. Marcha lenta satisfatória não encerra a avaliação de uma falha que surgia sob carga. Aproveitar o uso normal; não exigir que o proprietário provoque uma falha para obter uma conclusão.
- Separar efeito observado de causa. Mudanças de combustível, acessórios, percurso, condições ambientais e configuração da coleta podem afetar a comparação.
- Verificar persistência em percursos independentes e comparáveis. Não transformar dezenas de janelas sobrepostas em dezenas de confirmações independentes nem escolher somente os melhores trechos posteriores.
- Se contadores por cilindro estiverem disponíveis, aplicar as condições de atualização descritas na [investigação do Mode $06](FALHAS_POR_CILINDRO_E_MODE06.md). Contagens cumulativas, médias históricas e janelas não são intercambiáveis.

Uma primeira observação pode ser rápida; a conclusão deve amadurecer conforme chegam condições relevantes. O produto precisa distinguir melhora no comportamento observado, ausência de recorrência durante o acompanhamento e confirmação abrangente do reparo. A informação de peças e procedimentos realizados continua pertencendo ao registro da oficina.
