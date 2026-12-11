# Scripting do Torque como extensão da coleta

Pesquisa documental em 10/12/2026, America/Fortaleza, a partir do template CoreScript enviado pelo proprietário. Nenhum script foi executado ou instalado nesta etapa.

## Alcance do achado

O Torque oferece scripts internos isolados, com classes autorizadas. CoreScripts podem permanecer ativos; scripts de botão são acionados pelo usuário. A documentação confirma sensores criados por script e comunicação OBD. Isso permite investigar uma extensão da coleta dentro do aplicativo atual. [Scripting, documentação oficial](https://wiki.torque-bhp.com/view/Scripting).

Ainda são três questões independentes: o script funcionar na instalação auditada, a ECU disponibilizar a informação desejada e essa informação chegar ao Car Collector. A existência do editor não resolve as três.

## Leitura do template recebido

As cinco declarações iniciais identificam o script e devem permanecer antes de comentários ou outras instruções. O código recebido contém funções vazias e `onSensorRead` comentado; portanto, ainda não implementa coleta ou análise.

O próprio comentário do template estabelece que, se `main` existir e terminar, os callbacks de conexão e leitura deixam de receber eventos. O `main` vazio termina imediatamente. Para um observador orientado a eventos, a opção coerente é não definir `main` e implementar os callbacks necessários. Se houver um laço em `main`, ele deve encerrar por `stop`, sem espera ocupada. Os limites informados para `onInit` e `stop` são de execução, não a frequência de aquisição dos sensores.

Conexão com o adaptador, comunicação com a ECU e funcionamento do motor devem continuar sendo estados distintos. O callback de conexão não deve ser usado sozinho para concluir que o motor deu partida.

## APIs verificadas

| Classe | Capacidade documentada | Limite para a investigação |
|---|---|---|
| `Sensor` | Identificador, nomes, unidade, valor e criação de sensores de script | Não há timestamp de aquisição nos métodos publicados |
| `OBD` | Estado de comunicação, erros, protocolo, solicitação/resposta e exclusividade | Suporte a Mode $06 na ECU e comportamento real precisam ser consultados |
| `Time` | Relógio civil, tempo desde o boot e espera em `main` | Tempo do callback não comprova o instante físico da medição |
| `Log` | Registro de mensagens no log do script | Não é uma API de upload ao endpoint |
| `Vehicle` | Configurações do perfil do veículo | O combustível configurado não mede a composição do tanque |

Fontes oficiais: [Sensor](https://wiki.torque-bhp.com/view/Class:Sensor), [OBD](https://wiki.torque-bhp.com/view/Class:OBD), [Time](https://wiki.torque-bhp.com/view/Class:Time), [Log](https://wiki.torque-bhp.com/view/Class:Log) e [Vehicle](https://wiki.torque-bhp.com/view/Class:Vehicle).

`Sensor.getValue()` pode retornar zero antes de existir valor e também solicita atualização. A variante com valor padrão permite representar ausência, mas a atualização continua podendo ser assíncrona. Não interpretar o retorno como prova de leitura nova; evitar que callbacks disparem consultas adicionais em ciclo. Sensores de script são removidos quando o script para ou reinicia, segundo a documentação da classe.

`OBD.sendCommandGetResponse` enfileira solicitações e pode retornar ausência por timeout ou desconexão. `OBD.isSensorSupported` trata PIDs do modo 01, não a disponibilidade de monitores do modo 06. O acesso exclusivo interrompe a comunicação normal do Torque enquanto retido; não deve ser requisito presumido de toda consulta de leitura. Não transferir automaticamente permissões da API AIDL de plugins para a API de scripting.

## Integração que permanece por demonstrar

A lista de classes autorizadas consultada não documenta cliente HTTP, `fetch` ou sockets. Não foi demonstrado envio direto ao endpoint por um script. A alternativa a investigar é criar um sensor derivado e confirmar sua seleção, identificação e entrega pelo web logging existente. A disponibilidade ao restante do aplicativo não prova inclusão no upload.

Para os [resultados de falha por cilindro](FALHAS_POR_CILINDRO_E_MODE06.md), a API OBD fornece um caminho de investigação. A documentação não garante que o modo seja aceito nessa instalação, que a ECU responda nem que a resposta já venha decodificada. Ausência de suporte não deve ser convertida em contagem zero.

Para os [retratos por contexto](RETRATOS_E_CONTEXTO.md), callbacks podem ajudar a observar a cadência e o estado da coleta. Eles não transformam o RPM OBD no sinal elétrico do virabrequim nem garantem frescor físico de cada sensor.

## Compatibilidade da versão auditada

Na auditoria anterior foi identificada a versão 1.12.108. No [fórum oficial sobre scripting nessa versão](https://torque-bhp.com/community/main-forum/scripting-broken-in-1-12-108-patch/), o desenvolvedor reconhece um problema após relato envolvendo `Sensor.getSensorById`. O [changelog](https://torque-bhp.com/community/main-forum/torque-changelog-2/) consultado lista correções de scripting como previstas para 1.12.109.

Esses registros foram recuperados em conteúdo indexado do domínio oficial; a abertura direta das duas páginas não retornou conteúdo nesta pesquisa. Não foi verificada a disponibilidade atual de uma atualização na loja. O relato não comprova que todo callback ou método falhe no aparelho auditado.

## Validação proposta

Primeiro, verificar execução mínima e ciclo de vida do script na versão instalada, sem depender do carro. Depois, confirmar criação e transporte de um valor sintético explicitamente identificado como teste, excluído de métricas e conclusões sobre o veículo. Na próxima conexão ao carro, verificar callbacks, valores ausentes e atualização, e investigar consultas de leitura OBD separadamente.

Preservar a coleta atual durante a avaliação e medir qualquer efeito na cadência. Nenhuma conclusão de saúde ou comparação após manutenção deve depender dessa extensão antes de sua validação. Esta etapa registra uma possibilidade de integração; não entrega um coletor novo nem altera o serviço existente.
