# Falhas por cilindro: sinal do virabrequim e resultados da ECU

Registro de raciocínio e pesquisa em 10/12/2026, America/Fortaleza. Proposta documental; nenhuma alteração de coleta, aplicativo, ECU ou painel foi feita nesta etapa.

## Pergunta e conclusão

A hipótese levantada pelo proprietário é buscar a informação que permitiu à ECU atribuir a falha ao cilindro 4, em vez de depender somente da correlação entre sinais compartilhados pelo motor.

O caminho é tecnicamente válido. A prioridade de investigação passa a ser descobrir se a ECU exporta resultados do monitor de falhas por cilindro. O sinal elétrico do sensor de posição do virabrequim, o valor de RPM consultado por OBD e o resultado do monitor de misfire são informações diferentes. A existência de P0304 comprova que houve uma atribuição reportada pela ECU; não comprova a disponibilidade externa do sinal bruto nem de todos os seus resultados intermediários.

Sinais comuns continuam necessários para interpretar contexto e hipóteses de causa. Sozinhos, STFT, LTFT e MAF não fornecem uma medição individual de combustível, compressão ou contribuição mecânica do cilindro 4.

## Como a atribuição funciona

O material técnico Nissan explica que a ECU observa pelo CKP a aceleração do virabrequim após cada curso de potência. Uma contribuição menor pode caracterizar falha de combustão. Isso é uma inferência a partir da rotação, não uma medição direta de força ou pressão. [Nissan & Infiniti Tech News, agosto de 2011, página 17](https://automotivetechinfo.com/wp-content/uploads/2011/08/Diagnosing-Nissan-P030x-Codes.pdf).

A identificação também depende da posição e da fase do motor. O manual HR16DE descreve o sensor de comando como referência de identificação de cilindro; é uma fonte de outro mercado, usada aqui para o princípio de funcionamento. [Manual Nissan, EC-20](https://jdmfsm.info/Auto/Japan/Nissan/Versa/N17%20Versa%20Sedan%20%282012-2014%29/2014%20Versa%20N17%20Sedan%20Service%20Manual%20USDM%20%28SM14E1N17U0%29/EC.pdf).

O PID de RPM entrega um valor numérico de rotação. Sua resposta não contém a sequência de intervalos entre dentes do virabrequim. Solicitar esse PID com maior frequência não transforma a resposta em captura do CKP. A documentação do [ELM327, seção Talking to the Vehicle](https://www.elmelectronics.com/wp-content/uploads/2017/01/ELM327DS.pdf) exemplifica a solicitação `01 0C` e a conversão dos dois bytes de dados em RPM.

## Resultados documentados e limite de aplicação

O manual **2014 Versa Sedan HR16DE, edição USDM, revisão abril de 2013**, EC-94/95, relaciona estas identificações para o cilindro 4:

| OBD MID | TID | Resultado descrito |
|---|---|---|
| `A1` | `83` | Contagem na janela de 1.000 revoluções |
| `A1` | `8C` | Contagem na janela de 200 revoluções |
| `A5` | `0B` | Média móvel exponencialmente ponderada dos últimos dez ciclos de condução |
| `A5` | `0C` | Contagem do último/atual ciclo de condução |

Identificadores em hexadecimal. A introdução, EC-88, ressalva que o scanner mostra os itens efetivamente fornecidos pela ECM. A tabela não confirma suporte na versão brasileira flex. [Fonte: manual Nissan](https://jdmfsm.info/Auto/Japan/Nissan/Versa/N17%20Versa%20Sedan%20%282012-2014%29/2014%20Versa%20N17%20Sedan%20Service%20Manual%20USDM%20%28SM14E1N17U0%29/EC.pdf).

O serviço OBD `$06` pode oferecer resultados de monitores contínuos, incluindo misfire; disponibilidade e interpretação variam por veículo. Ele não equivale à lista de parâmetros atuais do serviço `$01`. [Manual oficial Snap-on](https://www.snapon.com/DiagnosticsManuals/SOLUS%20Legend_NA/Content/Common/OBD/OBDII%20Service%20Modes.htm).

## Situação conhecida no Car Collector

O [catálogo local auditado](CATALOGO_LOCAL_TORQUE_2026-12-10.md) reúne 70 definições selecionadas para registro. Nenhuma foi identificada como contador de falhas por cilindro. A [reanálise do histórico](ANALISE_STFT_LTFT_2026-12-10.md) também não dispunha desses contadores.

Isso descreve a cobertura examinada. Não prova ausência do recurso na ECU, no aplicativo inteiro ou em um scanner especializado. A inspeção do celular e a pesquisa documental não substituem uma resposta do veículo ao serviço `$06`.

A API pública do Torque oferece envio de solicitações e recomposição de respostas. Seu comentário de permissões não inclui `$06` entre os modos liberados por padrão; outros modos requerem permissão no aplicativo. Isso documenta uma condição de uma eventual integração via plugin, não comprova o comportamento da interface de testes do Torque instalado. [ITorqueService.aidl](https://torque-bhp.com/api/ITorqueService.aidl).

## Correções comuns e ações individuais

Os trims do banco representam controle compartilhado. Uma correção comum pode alterar também os cilindros que estavam queimando adequadamente; o significado causal depende do regime e da estratégia da ECU. A leitura de oxigênio pode descrever corretamente o escape e, ainda assim, não revelar por si só a origem do problema.

Também não se deve concluir que a ECU só atua coletivamente. A Nissan descreve situações em que uma falha leva ao corte de um injetor e à mudança dos trims do banco. Esse exemplo não demonstra que o corte ocorreu no Versa analisado. [Nissan TechNews, Spring 2017, páginas 25–26](https://automotivetechinfo.com/wp-content/uploads/2017/05/Nissan-TechNews-2017-Spring.pdf).

## Verificação proposta para a próxima conexão ao veículo

1. Consultar os monitores suportados e preservar as respostas do serviço `$06`. Procurar resultados por cilindro, sem presumir que a tabela USDM esteja implementada.
2. Confirmar cilindro, identificador do teste, unidade, escala, limites e significado temporal. Distinguir contagem, taxa, janela por revoluções e média histórica.
3. Verificar quando o resultado muda e se corresponde ao ciclo atual ou anterior. Zero, falta de resposta, monitor não executado e valor antigo devem ter estados distintos.
4. Verificar separadamente se o Torque lê o resultado e se o encaminha ao endpoint. Caso o serviço genérico não o exponha, investigar a cobertura de diagnóstico Nissan para a ECU específica. Não presumir que outro adaptador, sozinho, resolve a ausência de dados.
5. Só depois definir uma integração e seus testes. Preservar os registros existentes e os dados diagnósticos antes de qualquer limpeza de códigos.

Para o painel, a proposta é associar os resultados individuais ao contexto de RPM, carga, temperatura, mistura e frescor de cada leitura. Somente contagens cumulativas confirmadas podem gerar diferenças entre consultas; reinícios e mudanças de ciclo interrompem essa comparação. Um resultado de janela móvel ou média histórica não deve ser subtraído como contador cumulativo.

Se houver atualização suficiente, a janela de 30 segundos poderá informar quais cilindros acumularam falhas naquele intervalo e em quais condições. Se o resultado atualizar apenas ao final de um ciclo, a conclusão deve permanecer no nível do ciclo. A periodicidade precisa ser medida antes de prometer correlação por segundo.

O contador pode localizar e quantificar a manifestação, sem identificar sozinho sua causa. O eventual acesso anterior à luz ou ao código confirmado seria antecipação do aviso ao condutor. Como o contador é produzido pela própria ECU, ele não demonstra antecipação da detecção interna da ECU. Uma previsão independente exige avaliação separada, usando somente informações disponíveis antes do evento.

## Conferência desta etapa

- Fontes técnicas primárias consultadas; edição e mercado do manual identificados.
- Catálogo selecionado conferido, sem atribuir a ele a cobertura completa da ECU.
- Nenhuma consulta ao veículo, instalação, alteração de configuração ou modificação de runtime nesta etapa.
- Não há alegação de suporte confirmado no Versa brasileiro nem de causa mecânica determinada.
