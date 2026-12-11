# Consulta local do catálogo selecionado no Torque

Verificação realizada em 10 de dezembro de 2026, com o celular conectado por USB ao notebook. Torque 1.12.108, Android 16.

## Resultado

A configuração salva do aplicativo contém 70 parâmetros selecionados para registro: 69 marcados como nativos do Torque e um personalizado. Todos os 26 identificadores pendentes na [auditoria do servidor](AUDITORIA_SINAIS_TORQUE_2026-12-10.md) estão presentes nessa configuração com nome e unidade armazenados.

O conjunto inclui leituras OBD, cálculos do aplicativo e dados do telefone. Não corresponde a 70 sensores físicos, não é a lista completa de PIDs suportados pela ECU e não comprova que todos foram recebidos ou interpretados pelo Car Collector.

O [snapshot de metadados](evidence/torque-logging-catalog-2026-12-10.json) preserva as 70 definições selecionadas. Ele não contém medições, coordenadas, identificadores de dispositivo ou perfil, endpoints nem credenciais.

## Fonte e validação

A fonte efetivamente consultada foi o arquivo torqueConf.dat que o Torque mantém em seu diretório externo. Foram extraídos somente os campos de definição dos itens de logging: identificador, nome completo, abreviação, unidade, indicação de personalização, equação quando existente e limites/escala de apresentação.

A extração em Python foi confrontada com o carregamento do mesmo arquivo por java.util.Properties. Os valores selecionados coincidiram integralmente. O resumo SHA-256 da representação canônica desses metadados é aa74506981ca7d191f26638f9025803f294d6a0d27f9b357a94bbd533c9ab6e5.

A definição de um parâmetro e sua seleção para registro são fatos de configuração. Elas não comprovam suporte, resposta correta da ECU, chegada ao servidor ou uso pelo painel. Limites de mostradores não são limites de saúde do motor.

## k114 identificado nesta instalação

| Propriedade | Valor armazenado |
| --- | --- |
| Identificador decimal | 276 |
| Identificador hexadecimal / upload | 0x114 / k114 |
| Nome completo | PIDEditor_TESTPID |
| Nome curto | O2 Bank 1 Sensor 1 |
| Unidade | V |
| Equação | A/200 |
| Marcado como personalizado | Sim |
| Escala | 1.0 |

A definição foi encontrada tanto no cadastro do PID personalizado quanto no item de logging de índice 40. Isso resolve a ausência de definição local registrada na pesquisa anterior.

A equação A/200 é a definição usada para transformar o byte A da resposta em volts. Ela não deve ser reaplicada aos números do upload que já foram calculados pelo Torque.

O nome aponta para tensão da sonda de oxigênio banco 1, sensor 1. A inspeção confirma como o aplicativo definiu o campo; não demonstra, por si só, que cada resposta do carro correspondeu corretamente a essa definição.

k114 permanece distinto de kff1214. Os dois podem representar a mesma grandeza por caminhos diferentes, mas não devem ser fundidos nem contados como duas evidências físicas independentes. A diferença entre suas séries pode envolver atualização, consulta ou definição. O mapeamento de um PID personalizado deve ter escopo de instalação/perfil e definição, não ser promovido a regra universal pelo número do PID.

## Unidades e nomes que a configuração esclareceu

| Campos | Definição local |
| --- | --- |
| kff1296, kff1297, kff1298 | Percentuais de condução urbana, rodoviária e em marcha lenta, em % |
| kff129a | Bateria do dispositivo Android, em % |
| kff1266, kff1267, kff1268 | Tempo total da viagem, parado e em movimento, em s |
| kff1208, kff5203 | Consumo médio da viagem e de longo prazo em L/100 km |
| kff125c | Custo de combustível da viagem; unidade armazenada como cost |
| kff126d, kff126e | Custo por distância; unidade armazenada como R$/km |
| kff1269 | Eficiência volumétrica calculada, em % |
| kff126a | Autonomia estimada, em km |
| kff1010, kff123b | Altitude GPS em m e direção de deslocamento em Degrees |

As definições confirmam as interpretações encontradas na [pesquisa documental](MAPEAMENTO_PIDS_TORQUE.md), inclusive a distinção entre bateria Android e carga do motor e entre custo e volume de combustível.

## Divergência de custo por distância continua aberta

O fato novo é que os dois itens de custo por distância estão gravados na configuração atual com a unidade R$/km. Isso ainda não demonstra que o número recebido no upload histórico esteja nessa unidade.

Na gravação analisada anteriormente, a relação entre custo por distância, distância da viagem e custo total apresentou fator próximo de 1,60934. Isso favorecia uma interpretação por milha quando a distância da viagem é considerada em quilômetros.

As duas evidências ficam preservadas: unidade armazenada atualmente e relação numérica histórica. Não foi estabelecido se a diferença decorre da unidade interna do transporte, de conversão de apresentação, de alteração de configuração entre momentos ou de outra particularidade do aplicativo. Não converter automaticamente nem declarar o conflito encerrado.

Os campos MPG também seguem sem explicitar, na própria string de unidade, se o galão é americano ou imperial. A inferência por relação com km/L continua válida apenas para a gravação examinada.

## MAF e MAP

MAF, k10, consta da seleção atual com unidade g/s. MAP, kb, não consta entre os 70 itens selecionados.

A ausência do MAP nessa seleção não comprova que a ECU não o suporte. A auditoria do servidor também não encontrou valores desse campo na sessão examinada. Este levantamento não criou leituras ausentes nem alterou a seleção do aplicativo.

## Estado do acesso e da implementação

O ADB USB estava autorizado. A tentativa inicial de instalar um consultor mínimo para a API foi recusada pelo Android com INSTALL_FAILED_USER_RESTRICTED. O consultor não foi instalado e a API não foi consultada. Depois da leitura do arquivo de configuração, a instalação deixou de ser necessária e não foi repetida.

A consulta foi de leitura. Nenhuma configuração de PID ou logging do Torque foi alterada, e não houve mudança no parser, painel, banco ou serviço do Car Collector.

O ganho desta rodada é completar a identificação local dos 26 códigos e preservar as unidades configuradas como evidência. A integração ao backend e a resolução das unidades de transporte ainda são etapas separadas.
