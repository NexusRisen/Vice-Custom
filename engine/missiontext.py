# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Missions tab's descriptions in Brazilian Portuguese, the English of the two missions that had none, and the names
of the five chapters (missions.read 'about' and 'chapterTitles'). Read only: nothing here is written to a save.

PT: {mission id (missions.py): text}, all 101. Each is a short text written for this page from the English description
the tab shows (missionbios.py, missionbios_gtabase.py), or from EN below; not the game's own Portuguese, which isn't
known here. Mission titles stay as the game writes them in English.

EN: the two missions with neither the game's replay text nor a GTABase.com page (missionbios_gtabase.NO_BIO):
  com_dlr_cook  Spin on This: from gta.guide and heistatlas.com (read 30 Dec 2026), which agree on the premise.
  ant_recov     Dubious Provenance, chapter 4: only what missions.py knows of it, that it is the statue's recovery and is
                recorded in chapter 4. The guides read tell the statue's story as one chapter 3 mission, so nothing more is
                said here.

CHAPTERS: the names PC Gamer and Tech Nerdiness both give. Tech Nerdiness (25 Nov 2026) and Player.One (1 Dec 2026) also
list the missions by chapter, and agree with missions.py's chapter for every mission they name."""

CHAPTERS = {1: 'Just Like Paradise', 2: 'Paradise Lost', 3: 'Tits Ass Drug Money', 4: 'Vice City, Baby', 5: 'Top of the World, Ma'}

EN = {
    'com_dlr_cook': "Once Jason has wrecked enough Kitty Litter labs, Tyrone calls him to a diner outside Grayson. The two "
                    "follow the trail to the main lab, at a motel, to put its maker, Rocky Chavez, out of business.",
    'ant_recov': "The recovery of the statue Jason and Lucia left with the antiques dealer Benedict Halifax. The game records "
                 "it in chapter 4, apart from the rest of Dubious Provenance.",
}

PT = {
    # Chapter 1
    'int_prolo': "Lucia conversa com uma conselheira da prisão sobre como foi presa e sobre a chance de sair antes do prazo.",
    'int_chase': "Jason e Cal saem de barco para recolher os pacotes de drogas que Donnie joga do avião. Quando o negócio de Donnie com os Kingfishers dá errado, Jason precisa entrar no território deles, em Pelican Valley, para trazê-lo de volta.",
    'ft_amuco': "Jason precisa de uma arma longa nova e vai à Ammu-Nation perto de casa, onde o vendedor Andrew deixa que ele escolha entre uma escopeta e um rifle tático.",
    'ft_kmodshp': "O '70 Ganado de Jason está em mau estado, então ele o leva à Coastal Auto Care, onde Joey pode consertar o motor e refazer a pintura.",
    'com_kbos_shop': "Brian manda Jason cobrar o aluguel de um inquilino: uma loja de presentes que esconde um laboratório de ácido nos fundos. O funcionário do caixa não tem como pagar.",
    'com_kbos_colat': "Cal e Jason vão a Hamlet recuperar um pagamento devido a Brian, guardado no porta-malas de um Imponte Phoenix no pátio da polícia. Jason tira o carro de lá, passa no Pay 'n' Spray e o entrega no depósito de Brian.",
    'com_kbos_neighb': "Ao cobrar o aluguel de Mandy, uma das inquilinas de Brian, Jason acaba ajudando com uns consertos na casa.",
    'com_kbos_radr': "Arnold, intermediário de Brian há anos, sumiu depois da confusão com os Kingfishers. Jason busca Cal e os dois vão a Maroon Key procurá-lo perto da estação de radar.",
    'csc_trh_chart': "Jason ajuda Kenton guiando uma despedida de solteiro em um mergulho até um naufrágio, que serve de disfarce para caçar tesouros. O mergulho dá errado, mas Jason encontra um tesouro e aceita trabalhar com Kenton.",
    'com_sfh_mvfn': "Jason e Cal passam um tempo em casa e mudam os móveis de lugar para a chegada de Lucia. Pode ser a última noite de Jason como solteiro.",
    'int_priso': "Lucia sai da prisão e Jason a leva ao Rusty Anchor para comemorar com amigos. Kat, antiga colega de cela dela, aparece com o namorado rico, Mattia. Lucia quer que Jason trabalhe com ele, mas uma briga encerra a noite.",
    'int_bank': "O pagamento do serviço comunitário de Lucia precisa cair em uma conta, e nem ela nem Jason têm uma. Os dois se encontram no banco Fleeca de Key Lento para resolver isso.",
    'cti_pil_rd_bc_parent': "Jason vai buscar um pacote que Donnie, bêbado, deixou cair por engano nos Grassrivers.",
    'com_kbos_plndate': "Brian tem um novo trabalho para Jason na marina, e Lucia vai junto, curiosa para ver o que ele faz. Depois de limparem um barco, os dois saem de hidroavião para pegar um pacote com contrabandistas no noroeste do condado de Mariana.",
    'com_sfh_fltpk': "De volta à casa de Jason, Lucia apanha para montar uma mesa de centro. Jason a ajuda a terminar enquanto os dois deixam o lugar com cara de lar, e mostra a ela como segurar uma arma.",
    'int_plnsh': "Depois de escoltar para Brian um avião de contrabando que entra em Leonida sem ser visto, Donnie convence Jason a fazer uma parada fora dos planos para vender mercadoria roubada a uma gangue de motoqueiros. Tudo dá errado, mas Jason tira os dois de lá vivos.",
    'bil_fun': "Mattia encontra Jason e Lucia no Rusty Anchor, e um de seus homens tira a tornozeleira dela. Eles festejam com Kat em um iate em Vice City e depois no Club NINE1NINE. Na manhã seguinte, Mattia oferece um serviço bem pago: buscar uma bolsa em um armário no centro de visitantes dos Grassrivers.",
    'int_air': "Jason acompanha Brian e Lori para resolver o conflito de Donnie com os Kingfishers, mas o encontro é uma armadilha. Jason encontra Donnie morto e Lori é levada como refém. Ele e Brian a perseguem pelos Grassrivers e a salvam, e Brian decide largar o contrabando.",
    'com_kbos_clean': "Brian manda Jason ao trailer de Donnie, em Key Lento, para empacotar as coisas dele e sumir com o carro, para parecer que Donnie deixou a cidade e nada o ligue aos negócios de Brian.",
    'ho_par_keyco': "Cal está abatido com a morte de Donnie. Jason e Lucia o levam para pescar, para animá-lo e se despedir do amigo.",
    'bil_pick': "Jason e Lucia aceitam o serviço de Mattia. Ele os deixa no centro de visitantes, onde devem pegar uma bolsa em um armário no fim de uma longa passarela.",
    'bil_house': "Lucia volta à casa de Jason em Key Lento para pegar o dinheiro guardado e alguns pertences dele antes de os dois deixarem a cidade de vez.",
    'bil_wheel': "Lucia corre ao hospital de Vice City para tirar Jason de lá em uma cadeira de rodas, e os dois precisam abrir caminho juntos quando os problemas os alcançam.",
    # Chapter 2
    'mtl_wake': "Escondida em um motel de Port Gellhorn enquanto Jason se recupera, Lucia enfim abre a bolsa que pegaram no armário: dentro há uma pequena estátua de mulher e um HD que eles não têm como ler.",
    'mtl_ambul': "Lucia vai se livrar da ambulância que usou para fugir do hospital e dá de cara com uma gangue tentando roubá-la.",
    'ft_motel_shop': "Lucia atravessa a rua do Starlet Motel até a loja de conveniência Alpha para comprar suprimentos, de sopa e gaze a uma máquina de cortar cabelo e maquiagem, e leva tudo para o quarto.",
    'mtl_check': "Com Jason de cama no quarto do Starlet Motel, Lucia passa para vê-lo no fim de cada dia e cuida dele durante a recuperação.",
    'mtl_drive': "Jason sofre com o ferimento de bala e precisa de analgésicos. No motel, Lucia conhece Vicki, dançarina do Delights Cabaret, que mostra Port Gellhorn a ela e a apresenta a Dunk, um traficante local que diz conseguir o que eles precisam.",
    'up_mlspm': "Lucia vai à recepção do Starlet Motel saber quanto deve pelo quarto.",
    'ft_up_mmrent': "Lucia deve US$ 900 a Linda pelo quarto do Starlet Motel. Quando juntar o dinheiro, ela vai à recepção pagar, e quanto mais demorar, mais a dívida pode subir.",
    'com_mech_intr': "Lucia conhece o mecânico Moses Watkins, que lhe dá uma ferramenta para abrir carros e promete comprar qualquer veículo sem rastreador que ela trouxer.",
    'cti_mech_stfc': "Moses está de olho em um Canis Crawler e paga Lucia para roubá-lo.",
    'mtl_pain': "Jason precisa de analgésicos mais fortes, e Dunk tem um plano. Lucia o encontra no trailer dele, em Port Gellhorn, e os dois esperam na porta de uma loja de conveniência por um homem chamado Doctor Bill.",
    'mtl_mont': "Jason está recuperado, e ele e Lucia decidem fazer uma série de assaltos: primeiro o Hank's Waffles, depois uma loja de bebidas e um brechó.",
    'ho_par_frint': "Depois dos assaltos, Jason e Lucia tomam um café na cozinha do Starlet Motel e planejam algo maior, o bastante para recomeçar em Vice City, onde Dre'Quan, amigo de escola de Jason, pode recebê-los.",
    'mtl_cont': "Vicki percebe que Jason e Lucia estão por trás dos assaltos na região e propõe roubarem juntos o Delights Cabaret na noite das mulheres. Apesar de problemas com a turma do stripper Mario, eles saem com uma bolada.",
    'bil_motel': "Com dinheiro suficiente guardado, Jason e Lucia arrumam as malas, deixam o Starlet Motel de vez e partem para Vice City para encontrar Dre'Quan.",
    'mtl_mud': "O mecânico Wyman conta que há um bom prêmio no Thrillbilly Mud Club. Jason e Lucia vão até lá e conhecem o piloto Billy, que diz ter trabalho para eles se provarem do que são capazes em uma corrida.",
    'csc_drt_cnvy': "Depois da boa atuação no Thrillbilly Mud Club, Billy chama Jason e Lucia para assaltar um carro-forte com sua gangue no condado de Kelly. Eles escapam com o dinheiro, mas um dos motoqueiros desaparece.",
    # Chapter 3
    'clb_meet': "Jason e Lucia chegam a Vice City e ligam para Dre'Quan, velho amigo de Jason, que marca encontro no Jack of Hearts, um clube de strip em Crosstown que também abriga sua gravadora.",
    'clb_deal': "Boobie diz que Jason lhe deve um favor por hospedar os dois em seu apartamento e o manda a uma venda de drogas. Com Dre'Quan de apoio, Jason pega cocaína com Tyrone e a vende em Crosstown. Na volta, Cal tenta abrir o HD, sem sucesso, e lembra que Brian tinha um contato em Vice City que talvez consiga.",
    'rob_veh': "Brian e Lori Heder saem com Jason e Lucia para um encontro de casais em um bar no terraço, no leste de Vice City. Depois do jantar, Lucia vai de van até as docas procurar um contêiner marcado com a palavra SCOOP.",
    'ant_intro': "Jason e Lucia querem saber o que é de verdade a estátua do armário e a levam à Evelyn Andrews Antiques, em Capri, onde o negociante britânico Benedict Halifax se oferece para avaliá-la com discrição.",
    'csc_mom_flip': "Lucia encontra a mãe, Mia, que acabou de abrir uma imobiliária. O imóvel que ela precisa vender está em péssimo estado e, durante a limpeza, membros da gangue M7, que mora ao lado, as ameaçam com armas. Na saída, Mia pede que Lucia estrague a casa deles com uma escavadeira.",
    'csc_mom_msevn': "A gangue M7 sequestra Mia, e Lucia é capturada ao tentar salvá-la. Para sobreviver, Mia se oferece para achar uma sede melhor para o chefe Terro. O tenente Viper tenta tomar o comando, Lucia ajuda Terro a vencê-lo, e as duas são soltas com uma boa comissão.",
    'com_deal_intr': "Jason procura Tyrone, contato de Boobie, atrás de mais trabalho. Tyrone quer entrar no negócio da Kitty Litter, uma nova droga sintética que tomou conta de Vice City.",
    'com_dlr_miss': "Jason vai atrás de Charles e o encontra completamente dopado de Kitty Litter.",
    'com_rob_driveprep': "Antes de receber Jason e Lucia, Raul quer mais um teste: que Lucia pegue um carro em um desmanche de fachada em Salton. Ela o entrega em Balsero a Randy Kozlov, vendedor e receptador de carros de luxo, que promete mais trabalho.",
    'clb_scuff': "Dre'Quan convida Jason e Lucia para ver Roxy e Bae-Luxe, as Real Dimez, no Jack of Hearts, mas o rapper rival DWNPLY toma o palco. Roxy vai embora furiosa para uma festa, onde os amigos a encontram e todos fazem as pazes.",
    'com_cbo_cbint': "Boobie está fazendo cobranças e precisa que Jason dirija para ele pela cidade. No caminho, apresenta Yasmani, comerciante de Little Cuba que compra mercadoria roubada.",
    'rob_drive': "Jason e Lucia enfim conhecem Raul. Eles pegam um carro em uma garagem em Waxman Island e vão buscá-lo no sul de Ocean Beach.",
    'bil_red': "Ao voltar para o apartamento, Jason e Lucia flagram um roubo e perseguem os ladrões, que só queriam a roupa íntima da antiga moradora. O HD está a salvo, mas os dois decidem guardar a bolsa em um depósito.",
    'rob_boat_j': "Raul quer roubar uma carga valiosa que os irmãos Guardia levam em um comboio de barcos pelo rio. Lucia segue um chefe da gangue e o obriga a passar o controle dos barcos a Jason, que é descoberto. Mesmo assim, eles tomam a carga e despistam a gangue e a Guarda Costeira.",
    'rob_bank': "Raul apresenta Jason e Lucia à sua equipe, com Andrea, Karim e Felipe, e os manda assaltar uma série de bancos Fleeca, a começar por Washington Beach.",
    'ban_setup': "Raul revela seu grande plano: assaltar o Sinfrontera National Bank, onde o cartel colombiano La Polilla Negra lava dinheiro. Jason e Lucia estudam o banco e recebem a tarefa de achar Nicole Park, especialista na segurança do lugar.",
    'ban_rescu': "O assalto de Raul depende de Nicole Park, especialista na segurança do banco. Jason e Lucia vão a Waning Sands encontrá-la em uma casa vigiada e levá-la à sala de planejamento.",
    'clb_steal': "Dre'Quan quer se vingar de DWNPLY e pôr as Dimez de volta no topo. Jason se passa por fã e o ajuda a roubar o carro do rapper na loja da Eris, e os dois fogem do segurança Bush e da gangue Cash City.",
    'ban_explo': "Brian deve um favor a Raul por ter dado lugar a Jason e Lucia na equipe e consegue, com o velho contrabandista Pilot Pete, as armas para o assalto. Durante a descarga, a IAA e a polícia aparecem, e todos precisam fugir.",
    'ban_carte': "Andrea marca um encontro com Monty, homem importante da La Polilla Negra, em uma rinha de galos em Watson Bay e tenta dopá-lo. Depois de uma briga, ela e Lucia o levam a Vice City, onde a equipe o interroga pendurado sobre uma piscina cheia de jacarés.",
    'ban_safe': "Para Lucia treinar, Nicole quer uma versão menor do cofre do banco. O pornógrafo Gil tem um em sua mansão, em Peacock Estates, e Jason e Lucia entram escondidos em uma filmagem para roubá-lo.",
    'clb_video': "Dre'Quan está gravando em Crosstown o clipe de Cooties, música das Dimez, com o carro roubado de DWNPLY como estrela, e Lucia se junta a Roxy e Bae-Luxe no set.",
    'clb_tower': "Enquanto moram no apartamento de Bayside, Jason e Lucia trabalham para Boobie. Ele os manda ao Venture Apartments, em Rockridge, buscar os tijolos de cocaína que a gangue San4San lhe deve.",
    'ban_pkbmb': "Para criar uma distração e cortar as comunicações de emergência do banco, Karim manda Jason e Lucia plantar explosivos em torres de celular de Vice City. Eles também contam a Raul sobre Tomás e o HD, e ele promete ajudar depois do assalto.",
    'ban_final': "Com tudo pronto, a equipe de Raul ataca o Sinfrontera National Bank. Algum tempo depois, Raul promete um adiantamento e oferece ao casal uma suíte no Y Hotel.",
    'com_dlr_cook': "Depois que Jason destrói laboratórios de Kitty Litter suficientes, Tyrone o chama a uma lanchonete perto de Grayson. Os dois seguem a pista até o laboratório principal, em um motel, para acabar com o negócio do fabricante, Rocky Chavez.",
    # Chapter 4
    'mny_hotel': "Jason e Lucia se mudam para uma suíte no Y Hotel, arranjada por Valentina como parte da lavagem de dinheiro. Eles conhecem o concierge Santino, e Valentina promete uma reunião com o advogado Abraham Gonzalez, que pode ajudá-los a ter vidas novas.",
    'sfh_taxi': "Lucia relembra a última manhã que passou com Tomás e as horas que levaram à sua prisão.",
    'ant_recov': "A recuperação da estátua que Jason e Lucia deixaram com o antiquário Benedict Halifax. O jogo a registra no capítulo 4, separada do resto de Dubious Provenance.",
    'mny_car': "Valentina arranjou carros novos para Jason e Lucia. Santino, concierge do Y Hotel, os manda à Status Auto Imports, onde cada um escolhe um carro do showroom.",
    'csc_dig_data': "Valentina encontrou um advogado para Jason e Lucia. Os dois vão ao escritório de Abe Gonzalez, no centro de Vice City, pedir que ele assuma seus problemas com a justiça.",
    'mny_party': "Para garantir os serviços do advogado, Jason e Lucia fazem a segurança do astro de novelas Andrés de León. Na inauguração da sede da Megamundo Network, os revolucionários da FAP fazem reféns, e os dois salvam os convidados, entre eles César e Petra Navarro.",
    'air_tail': "Jason e Lucia levam o HD a Raul, que quer roubar uma equipe rival chefiada pelo fisiculturista Kordell Grant. Eles investigam o grupo na Ajax Gym e descobrem que o próximo golpe envolve o aeroporto de Vice City. Karim descobre que o HD era do herdeiro Giorgio Gallo.",
    'clb_heli': "Dre'Quan faz um ensaio promocional das Dimez e pede ajuda. Jason e Lucia o encontram em um prédio em Tequesta e sobem ao terraço, onde Lucia fotografa as Dimez em um helicóptero.",
    'air_train': "Lucia se aproxima de Nate, fisiculturista da turma de Kordell, treinando com ele por várias semanas. Com o tempo, conhece o resto do grupo e ganha acesso ao Trauma Floor, a área particular de Kordell na Ajax Gym.",
    'com_up_bbwor': "Para ganhar a confiança da equipe de Kordell, Lucia treina com eles na área particular da Ajax Gym.",
    'clb_promo': "Dre'Quan quer impressionar Royce Jones, dono da boate VYB, e precisa de Jason. Antes da reunião, ele arranja um relógio Crowex e roupas novas com Nola, em Ocean Beach.",
    'air_beach': "Para conquistar a confiança de Nate, Lucia o apoia em um esquema de venda de Synthol em Ocean Beach. Nate promete falar bem dela para Kordell.",
    'air_bus': "Cisco pede que Lucia o ajude a cobrar um diretor de filmes pornô que lhe deve dinheiro. Ela aceita, vendo aí uma chance de conquistá-lo.",
    'air_gang': "Cisco e Nate já estão do lado de Lucia, mas Raina continua desconfiada, e Andrea bola um plano. Jason e Lucia vão ao Velvet Palm Motel, em Tequesta, conseguir fotos dela.",
    'air_scope': "Jason trabalha como carregador de bagagens no aeroporto de Vice City, sob o comando de Omar. Durante o serviço, instala escutas para Karim ter acesso ao sistema de segurança.",
    'mny_escrt': "Jason faz a segurança de Andrés de León na boate The Vault, onde a FAP tenta sequestrá-lo. Eles escapam para a casa de Andrés e descobrem que levaram Rafa, o filho dele.",
    'clb_evi': "Jason e Dre'Quan entram na mansão de Dante Fresh e roubam o material que ele usa para chantagear Royce Jones. Briana, assistente de Royce, confirma que as Dimez serão a atração principal da reabertura da VYB.",
    'air_truck': "Kordell pede a ajuda de Lucia em um roubo. Enquanto ela encontra o grupo na base deles, em Salton, Jason entra escondido no prédio para fotografar os planos do golpe.",
    'mny_kidnp': "Jason e Lucia ajudam Andrés a resgatar o filho, Rafa, das mãos da FAP em uma fábrica de cimento. Gustavo, chefe de segurança dos Navarro, trabalhava com os sequestradores e acaba morto. Abe Gonzalez avisa que as novas identidades do casal estão prontas.",
    'clb_party': "Jason e Lucia ajudam a preparar o show das Dimez na VYB e enfrentam DWNPLY e seus capangas, que tentam tomar o lugar. Eles libertam as Dimez do camarim e assistem à apresentação, e Dre'Quan se despede para sair em turnê com elas.",
    'air_drone': "Jason e Karim usam um drone para vigiar Nate e Cisco em Ocean Beach e os veem ameaçar Omar para ter acesso ao aeroporto. Karim também recupera um vídeo do HD, que mostra a senadora e ex-estrela pop Camila Fuentes.",
    'air_hack': "Andrea tem um plano para Lucia passar pela segurança do aeroporto no dia do golpe. Jason se disfarça de entregador de comida para chegar ao sistema de segurança.",
    'air_recru': "Kordell chama Lucia à Ajax Gym e a leva a um galpão, onde ela precisa provar seu valor em uma luta contra ele. Depois, os dois vão a um bar em Riverbank.",
    'air_cater': "Raul manda Jason e Lucia roubarem um caminhão de comida do aeroporto para o golpe. Enquanto enchem bolsas com dinheiro falso para a troca, Raul fala do próprio filho e diz a Jason que talvez Tomás esteja melhor sem um pai como ele.",
    'air_final': "Chegou o dia do golpe no aeroporto. Lucia começa dentro do terminal, ao lado de Nate, enquanto Jason leva a equipe no caminhão de comida roubado até o terminal de cargas.",
    'rob_death': "Valentina descobriu a existência do HD e negocia com os interessados em comprá-lo, Camila Fuentes e Giorgio Gallo. Lucia pede que ela apresse as coisas e sai com Jason atrás de respostas.",
    'bil_confr': "Com a polícia vasculhando Vice City inteira, Jason e Lucia encontram Andrea no Aqua Stadium e seguem para a Big House Storage Inc. para ver um contato de Mattia.",
    # Chapter 5
    'coa_helis': "Na cobertura, Giorgio conta que usava o HD para chantagear a senadora Camila Fuentes e manter seu contrabando de cocaína. Agora precisa recuperar a carga apreendida pela Guarda Costeira, ou a máfia albanesa o mata. Com três ORCAS da Marinha, eles estudam a base e roubam um helicóptero.",
    'bil_law': "Com a polícia fora do caminho, Jason e Lucia visitam o advogado Abe Gonzalez para acertar um acordo que acabe com seus problemas na justiça.",
    'bil_boss': "Em seu spa, Giorgio promete a Jason e Lucia um perdão presidencial em troca de ajuda. Um matador da máfia albanesa interrompe a conversa e lhe dá uma última chance: destruir uma carga de cocaína que vai da América Latina para a Europa.",
    'bil_preg': "Kat entra em trabalho de parto na cobertura de Giorgio, e Mattia pede socorro a Jason e Lucia.",
    'coa_dog': "Para achar a cocaína rival em um enorme navio cargueiro, Giorgio precisa de uma arma secreta: Rocco, o melhor cão farejador da Guarda Costeira. Vinny e Lucia enganam os agentes com um navio de cruzeiro, pegam o cão e fogem de helicóptero.",
    'coa_ship': "Jason e Lucia ajudam a equipe de Giorgio a destruir a carga rival e a recuperar a cocaína apreendida na base da Guarda Costeira. Vinny e Liz morrem, mas a operação dá certo. Giorgio pede a Camila Fuentes que pare as buscas e deixa o casal na cobertura até a poeira baixar.",
    'bil_preci': "Depois da reunião com Abe, Giorgio trai Jason e Lucia, e os dois são presos separadamente. A promotora Danica Howard avisa Lucia que eles só serão livres se conseguirem o HD. Cada um escapa de policiais corruptos, até o confronto com Méndez.",
    'bil_pent': "Volte ao jogo antes do final para avançar rumo aos 100%, ou comece um jogo novo.",
    'com_show_trailer': "Randy tem os dois últimos carros de luxo para entregar nas docas de Millport, de onde serão exportados. Uma quadrilha rival os persegue, mas Jason, Randy e Lucia conseguem escapar.",
}
