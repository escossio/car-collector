# Coleta adaptativa orientada à pergunta e ao contexto

Proposta de arquitetura discutida em 10/12/2026, America/Fortaleza. Este registro amadurece uma hipótese de produto; não descreve uma política implantada nem demonstra ganho de aquisição.

## Ideia do proprietário

A camada de interpretação deve participar da escolha do que medir. Um conjunto de sinais acompanha o uso normal; uma mudança relevante ou uma intenção declarada, como avaliar um engasgo após manutenção, altera as prioridades e frequências de consulta.

O resultado desejado é produzir evidência mais útil para a pergunta do proprietário dentro da capacidade de comunicação disponível. A prioridade pode mudar durante a investigação, inclusive quando os dados enfraquecem a hipótese inicial. O tempo continua sendo necessário para prazos e tendências; o plano de aquisição deixa de ser fixo.

## Por que investigar essa arquitetura

A [API pública do Torque](https://torque-bhp.com/api/ITorqueService.aidl) afirma que aumentar os PIDs solicitados ou registrados pode reduzir a atualização individual. Ela também oferece informações sobre velocidade de leitura e última atualização pelo aplicativo. Isso fundamenta investigar redistribuição de consultas, sem prometer um ganho numérico antes de medir o conjunto adaptador, veículo e aplicativo.

Escolher melhor os dados pode ajudar a observar um episódio e avaliar uma intervenção. Não cria sensores ausentes nem identifica automaticamente a peça defeituosa.

## Responsabilidades propostas

1. **Interpretar a pergunta.** Transformar o relato em um objetivo de observação e registrar condições conhecidas e desconhecidas. "Engasgo" é uma queixa, não a confirmação de falha de injetor ou de ignição.
2. **Descobrir o que está disponível.** Considerar suporte, unidade, origem, atualização efetiva e custo de cada consulta. Dados calculados pelo aplicativo não devem ser tratados como novos sensores físicos.
3. **Manter uma observação mínima.** Preservar um conjunto pequeno de sinais de contexto com prazos de atualização, mesmo durante uma investigação específica. A seleção e os prazos dependem da aplicação e precisam de validação.
4. **Reconhecer contexto e mudança.** Interpretar o regime de funcionamento, a tendência e a persistência com dados válidos. Um valor ausente, antigo ou incoerente não é uma condição normal confirmada.
5. **Redistribuir o canal.** Aumentar a prioridade das informações que ajudam a distinguir hipóteses, reduzir outras consultas e respeitar o orçamento medido. Registrar cada mudança de foco e seu motivo.
6. **Reavaliar a hipótese.** Usar a nova evidência para manter, ampliar, substituir ou encerrar o foco. Informar insuficiência quando a pergunta exceder os dados disponíveis.

Um modelo de linguagem pode interpretar a queixa e ajudar a formular ou revisar o plano. A execução rápida deve ocorrer no telefone ou coletor junto ao veículo, com consultas permitidas, limites e comportamento previsível. O servidor pode manter histórico e fazer comparações posteriores. A reação da coleta não deve depender de disponibilidade ou latência da internet.

## Foco sem perder o contexto

A expressão "somente virabrequim e massa de ar" descreve a intenção de concentrar recursos, mas não deve se tornar uma regra de abandonar toda a observação restante. Uma hipótese errada poderia impedir a aquisição do dado que a refutaria. Prioridade maior e prazo máximo de atualização do conjunto mínimo devem coexistir.

O RPM genérico não é a sequência de pulsos do CKP. A [documentação ELM327](https://www.elmelectronics.com/wp-content/uploads/2017/01/ELM327DS.pdf), páginas 32–33, descreve o PID de RPM como valor numérico. Aumentar suas consultas não entrega o sinal bruto do sensor. [Resultados por cilindro](FALHAS_POR_CILINDRO_E_MODE06.md), quando suportados, são outra fonte e têm significado e atualização próprios.

Fenômenos diferentes justificam cadências diferentes. Consultar mais depressa que a atualização útil de uma fonte pode apenas repetir valores. A política deve evitar consultas indefinidamente pendentes e alternância incessante de foco provocada por ruído. Persistência, critérios distintos de entrada e saída e tempo de observação são mecanismos candidatos; nenhum limiar é fixado nesta proposta.

## Exemplo de temperatura

Tratar 100 °C como exemplo de discussão, não como limiar universal de defeito. A estratégia deve identificar a temperatura medida, a aplicação, o regime, a tendência e a validade da leitura. O manual Nissan HR16DE USDM descreve controle da ventoinha condicionado à temperatura, velocidade e ar-condicionado; não define nesta proposta um limite aplicável ao Versa flex brasileiro. [Manual Nissan, EC-39/40](https://jdmfsm.info/Auto/Japan/Nissan/Versa/N17%20Versa%20Sedan%20%282012-2014%29/2014%20Versa%20N17%20Sedan%20Service%20Manual%20USDM%20%28SM14E1N17U0%29/EC.pdf).

Uma subida persistente poderia priorizar temperatura, rotação, condição de movimento e contexto de carga, além de comando ou estado da ventoinha se efetivamente disponível. A consulta deve ajudar a compreender causas e condições associadas, sem concluir falha da ventoinha pela temperatura isolada. A política continua responsável pelo conjunto mínimo de observação.

## Exemplo de engasgo após oficina

O relato define uma investigação de funcionamento irregular e um marco de manutenção. O sistema busca no histórico as condições associadas à queixa, preserva uma base comparável e acompanha o uso normal posterior.

Uma seleção candidata inclui rotação, borboleta, contexto de carga, MAF, estado da malha e correções de mistura. Contadores por cilindro entram somente quando disponíveis e interpretados. As prioridades variam com a pergunta; não se deve exigir igualdade do próprio indicador cuja mudança se quer medir.

Mensagem fictícia ao proprietário:

> Estou acompanhando o comportamento relacionado ao engasgo. A marcha lenta já pôde ser comparada; ainda faltam condições de movimento semelhantes às do período anterior.

A [comparação após manutenção](COMPARACAO_APOS_MANUTENCAO.md) continua distinguindo melhora observada, causa e confirmação abrangente do reparo. Não se exige que o proprietário provoque uma falha para completar a avaliação.

## Integração com o Torque: possibilidade e limite

`Sensor.getValue` solicita atualização, que pode ficar pendente. `OBD.sendCommandGetResponse` entra em uma fila sujeita ao tráfego. A documentação dessas funções não garante prioridade nem prazo. [Sensor](https://wiki.torque-bhp.com/view/Class:Sensor) e [OBD](https://wiki.torque-bhp.com/view/Class:OBD).

Nas APIs públicas examinadas, não foi encontrado controle completo e dinâmico de prioridade ou frequência por PID, nem suspensão seletiva de todas as consultas nativas. O acesso exclusivo é documentado, mas interrompe a comunicação normal enquanto retido. Essa constatação não implica ausência de configurações de intervalo no aplicativo. Não tratar métodos marcados como internos como interface suportada. [API AIDL](https://torque-bhp.com/api/ITorqueService.aidl).

Adicionar solicitações a uma agenda que continua ocupada pode aumentar a fila. É necessário validar separadamente a qualidade da política e a capacidade de executá-la. O problema de compatibilidade da versão auditada permanece registrado na [pesquisa de scripting](SCRIPTING_TORQUE_E_COLETA.md).

Um coletor próprio é uma alternativa futura se o controle necessário não puder ser obtido pela integração suportada. A decisão depende de evidência sobre esse limite; esta proposta não substitui a coleta em funcionamento.

## Preservar a evidência produzida

- Registrar plano, versão, gatilho, prioridade, solicitação e resposta, quando disponíveis; separar horários do aplicativo e da ECU.
- Preservar dados anteriores ao gatilho em um buffer. Esse histórico terá a resolução que realmente foi adquirida; o sistema não recupera detalhes que nunca mediu.
- Guardar leituras úteis antes de reduzi-las para envio. Se o servidor receber apenas o último valor de cada intervalo, parte do ganho de aquisição pode ser perdida. Upload e leitura OBD precisam de avaliações separadas.
- Distinguir falta de consulta, falta de resposta, valor antigo e alteração física. Não preencher lacunas com zero ou presumir aquisição simultânea.
- Registrar mudanças na própria coleta. Mais amostras podem revelar mais picos sem piora do motor. Comparações devem considerar tempo, cobertura, regime e política; contagens brutas de amostras não bastam.
- Manter comparabilidade entre períodos de manutenção. Uma política nova após a oficina não pode parecer, sozinha, melhora ou piora mecânica.

## Como demonstrar utilidade antes de ampliar o escopo

Uma primeira etapa pode apenas observar o histórico e registrar quais decisões tomaria, sem alterar a aquisição. Isso verifica coerência e justificativas, mas não demonstra captura de eventos antes ausentes.

Depois, comparar uma política fixa e a candidata com o mesmo orçamento, condições controladas e uma referência adequada. Medir idade dos dados relevantes, atraso para obter contexto, timeouts, cobertura mínima e transições de foco. Reproduzir um CSV lento não demonstra que um coletor novo capturaria transientes que aquele arquivo não contém.

Para a experiência do proprietário, avaliar separadamente se as conclusões antes/depois são compreensíveis e se correspondem à evidência. O diferencial proposto é escolher informações úteis para uma pergunta e explicar o que elas permitem concluir. A eficácia e a eventual originalidade comercial ainda não foram demonstradas.
