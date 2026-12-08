"""The Knowledge page's articles: Paragon TV's lists (Overlay.py, WIKIPEDIA_ARTICLES, FUNFACTS_ARTICLES,
TRIVIA_ARTICLES, MYSTERIES_ARTICLES), copied as they are. Titles are Wikipedia's URL names ("Star_Wars")."""

# flake8: noqa

# Wikipedia Article Lists - Complete 9,800+ Article Library
WIKIPEDIA_ARTICLES = {
    # ============================================
    # SCIENCE FICTION (~1,000 articles)
    # ============================================
    'scifi_starwars': [
        'Star_Wars', 'The_Empire_Strikes_Back', 'Return_of_the_Jedi', 'The_Phantom_Menace',
        'Attack_of_the_Clones', 'Revenge_of_the_Sith', 'The_Force_Awakens', 'The_Last_Jedi',
        'The_Rise_of_Skywalker', 'Rogue_One', 'Solo:_A_Star_Wars_Story', 'The_Mandalorian',
        'The_Book_of_Boba_Fett', 'Obi-Wan_Kenobi_(TV_series)', 'Ahsoka_(TV_series)',
        'Andor_(TV_series)', 'Luke_Skywalker', 'Darth_Vader', 'Anakin_Skywalker',
        'Princess_Leia', 'Han_Solo', 'Chewbacca', 'C-3PO', 'R2-D2', 'Obi-Wan_Kenobi',
        'Yoda', 'Emperor_Palpatine', 'Darth_Maul', 'Count_Dooku', 'General_Grievous',
        'Boba_Fett', 'Jango_Fett', 'Ahsoka_Tano', 'Mace_Windu', 'Qui-Gon_Jinn',
        'Rey_(Star_Wars)', 'Kylo_Ren', 'Finn_(Star_Wars)', 'Poe_Dameron', 'BB-8',
        'Grogu', 'Din_Djarin', 'Millennium_Falcon', 'Death_Star', 'Star_Destroyer',
        'X-wing', 'TIE_fighter', 'Lightsaber', 'The_Force', 'Jedi', 'Sith',
        'Stormtrooper_(Star_Wars)', 'Clone_trooper', 'Tatooine', 'Coruscant', 'Hoth',
        'Endor_(Star_Wars)', 'Dagobah', 'Naboo', 'Mustafar', 'Beskar',
    ],
    
    'scifi_startrek': [
        'Star_Trek', 'Star_Trek:_The_Original_Series', 'Star_Trek:_The_Next_Generation',
        'Star_Trek:_Deep_Space_Nine', 'Star_Trek:_Voyager', 'Star_Trek:_Enterprise',
        'Star_Trek:_Discovery', 'Star_Trek:_Picard', 'Star_Trek:_Strange_New_Worlds',
        'Star_Trek:_Lower_Decks', 'Star_Trek:_Prodigy', 'James_T._Kirk', 'Spock',
        'Leonard_McCoy', 'Montgomery_Scott', 'Uhura', 'Hikaru_Sulu', 'Pavel_Chekov',
        'Jean-Luc_Picard', 'William_Riker', 'Data_(Star_Trek)', 'Worf', 'Geordi_La_Forge',
        'Deanna_Troi', 'Beverly_Crusher', 'Wesley_Crusher', 'Benjamin_Sisko',
        'Kira_Nerys', 'Odo_(Star_Trek)', 'Jadzia_Dax', 'Kathryn_Janeway',
        'Chakotay', 'Seven_of_Nine', 'The_Doctor_(Star_Trek:_Voyager)', 'Tuvok',
        'USS_Enterprise_(NCC-1701)', 'USS_Enterprise_(NCC-1701-D)', 'USS_Defiant',
        'USS_Voyager_(Star_Trek)', 'Klingon', 'Romulan', 'Vulcan_(Star_Trek)',
        'Borg', 'Ferengi', 'Cardassian', 'Q_(Star_Trek)', 'Starfleet', 'United_Federation_of_Planets',
        'Warp_drive', 'Transporter_(Star_Trek)', 'Tricorder', 'Phaser_(Star_Trek)',
        'Holodeck', 'Prime_Directive', 'The_Wrath_of_Khan', 'The_Voyage_Home',
        'First_Contact_(Star_Trek)', 'Khan_Noonien_Singh', 'Kobayashi_Maru',
    ],
    
    'scifi_doctorwho': [
        'Doctor_Who', 'The_Doctor_(Doctor_Who)', 'TARDIS', 'Dalek', 'Cyberman',
        'Weeping_Angel', 'Sonic_screwdriver', 'Gallifrey', 'Time_Lord', 'Regeneration_(Doctor_Who)',
        'Companion_(Doctor_Who)', 'First_Doctor', 'Second_Doctor', 'Third_Doctor',
        'Fourth_Doctor', 'Fifth_Doctor', 'Sixth_Doctor', 'Seventh_Doctor', 'Eighth_Doctor',
        'Ninth_Doctor', 'Tenth_Doctor', 'Eleventh_Doctor', 'Twelfth_Doctor',
        'Thirteenth_Doctor', 'Fourteenth_Doctor', 'Fifteenth_Doctor', 'Susan_Foreman',
        'Sarah_Jane_Smith', 'Rose_Tyler', 'Martha_Jones', 'Donna_Noble', 'Amy_Pond',
        'Rory_Williams', 'Clara_Oswald', 'River_Song_(Doctor_Who)', 'Bill_Potts',
        'The_Master_(Doctor_Who)', 'Davros', 'Rassilon_(Doctor_Who)', 'The_Rani_(Doctor_Who)',
    ],
    
    'scifi_films_classic': [
        '2001:_A_Space_Odyssey_(film)', 'Blade_Runner', 'Blade_Runner_2049',
        'The_Terminator', 'Terminator_2:_Judgment_Day', 'Terminator_3:_Rise_of_the_Machines',
        'Terminator_Salvation', 'Terminator_Genisys', 'Alien_(film)', 'Aliens_(film)',
        'Alien_3', 'Alien_Resurrection', 'Prometheus_(2012_film)', 'Alien:_Covenant',
        'The_Matrix', 'The_Matrix_Reloaded', 'The_Matrix_Revolutions', 'The_Matrix_Resurrections',
        'Close_Encounters_of_the_Third_Kind', 'E.T._the_Extra-Terrestrial',
        'Back_to_the_Future', 'Back_to_the_Future_Part_II', 'Back_to_the_Future_Part_III',
        'Jurassic_Park_(film)', 'The_Lost_World:_Jurassic_Park', 'Jurassic_Park_III',
        'Jurassic_World', 'Jurassic_World:_Fallen_Kingdom', 'Jurassic_World_Dominion',
        'Total_Recall_(1990_film)', 'RoboCop', 'RoboCop_2', 'RoboCop_3',
        'Predator_(film)', 'Predator_2', 'Predators_(film)', 'The_Predator_(film)',
        'Prey_(2022_film)', 'The_Thing_(1982_film)', 'The_Fly_(1986_film)',
        'A_Clockwork_Orange_(film)', 'Logan%27s_Run_(film)', 'Soylent_Green',
        'Planet_of_the_Apes_(1968_film)', 'Beneath_the_Planet_of_the_Apes',
    ],
    
    'scifi_films_modern': [
        'Inception', 'Interstellar_(film)', 'Arrival_(film)', 'Ex_Machina_(film)',
        'Mad_Max:_Fury_Road', 'District_9', 'Edge_of_Tomorrow', 'Looper_(film)',
        'Gravity_(2013_film)', 'The_Martian_(film)', 'Avatar_(2009_film)',
        'Avatar:_The_Way_of_Water', 'Dune_(2021_film)', 'Dune:_Part_Two',
        'Tenet_(film)', 'Annihilation_(film)', 'A_Quiet_Place', 'A_Quiet_Place_Part_II',
        'Minority_Report_(film)', 'I,_Robot_(film)', 'Elysium_(film)',
        'Chappie_(film)', 'Pacific_Rim_(film)', 'Pacific_Rim_Uprising',
        'Oblivion_(2013_film)', 'Lucy_(2014_film)', 'Passengers_(2016_film)',
        'Valerian_and_the_City_of_a_Thousand_Planets', 'Ghost_in_the_Shell_(2017_film)',
        'Ready_Player_One_(film)', 'Alita:_Battle_Angel', 'Ad_Astra_(film)',
        'Moon_(2009_film)', 'Sunshine_(2007_film)', 'Children_of_Men',
        'Snowpiercer', 'The_Maze_Runner_(film)', 'Divergent_(film)', 'The_Hunger_Games_(film)',
    ],
    
    'scifi_tv_shows': [
        'The_Twilight_Zone_(1959_TV_series)', 'The_Outer_Limits_(1963_TV_series)',
        'Battlestar_Galactica_(1978_TV_series)', 'Battlestar_Galactica_(2004_TV_series)',
        'Stargate_SG-1', 'Stargate_Atlantis', 'Stargate_Universe', 'Babylon_5',
        'Farscape', 'Andromeda_(TV_series)', 'Lexx', 'Space:_Above_and_Beyond',
        'The_Expanse_(TV_series)', 'Westworld_(TV_series)', 'Black_Mirror',
        'Stranger_Things', 'Altered_Carbon', 'The_Orville', 'Foundation_(TV_series)',
        'For_All_Mankind_(TV_series)', 'Severance_(TV_series)', 'Silo_(TV_series)',
        'Lost_(TV_series)', 'Fringe_(TV_series)', 'The_X-Files', 'Firefly_(TV_series)',
        'Serenity_(2005_film)', 'Dark_(TV_series)', 'The_Handmaid%27s_Tale_(TV_series)',
        '3_Body_Problem_(TV_series)', 'Raised_by_Wolves_(American_TV_series)',
        'The_Man_in_the_High_Castle_(TV_series)', 'Counterpart_(TV_series)',
        'Sense8', 'Timeless_(TV_series)', 'Travelers_(TV_series)', '12_Monkeys_(TV_series)',
        'Quantum_Leap', 'Sliders_(TV_series)', 'Heroes_(American_TV_series)',
        'The_4400', 'Warehouse_13', 'Eureka_(American_TV_series)', 'Continuum_(TV_series)',
    ],
    
    'scifi_literature': [
        'Dune_(novel)', 'Dune_Messiah', 'Children_of_Dune', 'God_Emperor_of_Dune',
        'Foundation_(Asimov_novel)', 'Foundation_and_Empire', 'Second_Foundation',
        'Foundation_series', 'I,_Robot', 'The_Caves_of_Steel', 'The_Naked_Sun',
        'The_End_of_Eternity', 'The_Gods_Themselves', 'Neuromancer', 'Count_Zero',
        'Mona_Lisa_Overdrive', 'Snow_Crash', 'The_Diamond_Age', 'Cryptonomicon',
        'The_War_of_the_Worlds', 'The_Time_Machine', 'The_Invisible_Man',
        'Nineteen_Eighty-Four', 'Animal_Farm', 'Brave_New_World', 'Fahrenheit_451',
        'The_Martian_Chronicles', 'The_Illustrated_Man', 'The_Hitchhiker%27s_Guide_to_the_Galaxy',
        'The_Restaurant_at_the_End_of_the_Universe', 'Life,_the_Universe_and_Everything',
        'Ender%27s_Game', 'Speaker_for_the_Dead', 'Xenocide', 'Starship_Troopers',
        'The_Forever_War', 'The_Moon_Is_a_Harsh_Mistress', 'Stranger_in_a_Strange_Land',
        'Hyperion_(Simmons_novel)', 'The_Fall_of_Hyperion', 'Endymion_(Simmons_novel)',
        'The_Left_Hand_of_Darkness', 'The_Dispossessed', 'Do_Androids_Dream_of_Electric_Sheep%3F',
        'The_Man_in_the_High_Castle', 'Ubik', 'A_Scanner_Darkly', 'Flow_My_Tears,_the_Policeman_Said',
        'Solaris_(novel)', 'Ringworld', 'Rendezvous_with_Rama', 'Childhood%27s_End',
        'The_Handmaid%27s_Tale', 'Oryx_and_Crake', 'The_Year_of_the_Flood',
    ],
    
    'scifi_authors': [
        'Isaac_Asimov', 'Arthur_C._Clarke', 'Robert_A._Heinlein', 'Philip_K._Dick',
        'Ray_Bradbury', 'Ursula_K._Le_Guin', 'William_Gibson', 'Neal_Stephenson',
        'Frank_Herbert', 'Orson_Scott_Card', 'Dan_Simmons', 'Kim_Stanley_Robinson',
        'Octavia_E._Butler', 'Samuel_R._Delany', 'Harlan_Ellison', 'Theodore_Sturgeon',
        'Alfred_Bester', 'Joe_Haldeman', 'Larry_Niven', 'Jerry_Pournelle',
        'Frederik_Pohl', 'C._J._Cherryh', 'Lois_McMaster_Bujold', 'Vernor_Vinge',
        'Greg_Egan', 'Alastair_Reynolds', 'Peter_F._Hamilton', 'Iain_M._Banks',
        'Ann_Leckie', 'N._K._Jemisin', 'John_Scalzi', 'Cory_Doctorow',
    ],
    
    # ============================================
    # FANTASY (~800 articles)
    # ============================================
    'fantasy_lotr': [
        'The_Lord_of_the_Rings', 'The_Fellowship_of_the_Ring', 'The_Two_Towers',
        'The_Return_of_the_King', 'The_Hobbit', 'The_Silmarillion',
        'The_Lord_of_the_Rings:_The_Fellowship_of_the_Ring_(film)',
        'The_Lord_of_the_Rings:_The_Two_Towers_(film)',
        'The_Lord_of_the_Rings:_The_Return_of_the_King_(film)',
        'The_Hobbit:_An_Unexpected_Journey', 'The_Hobbit:_The_Desolation_of_Smaug',
        'The_Hobbit:_The_Battle_of_the_Five_Armies', 'The_Rings_of_Power',
        'Frodo_Baggins', 'Bilbo_Baggins', 'Gandalf', 'Aragorn', 'Legolas',
        'Gimli_(Middle-earth)', 'Boromir', 'Samwise_Gamgee', 'Meriadoc_Brandybuck',
        'Peregrin_Took', 'Gollum', 'Sauron', 'Saruman', 'The_One_Ring',
        'Middle-earth', 'The_Shire', 'Rivendell', 'Lothlórien', 'Mordor',
        'Gondor', 'Rohan_(Middle-earth)', 'Isengard', 'Minas_Tirith', 'Mount_Doom',
        'Elrond', 'Galadriel', 'Arwen', 'Éowyn', 'Faramir', 'Théoden',
        'Thorin_Oakenshield', 'Smaug', 'Balrog', 'Nazgûl', 'Shelob',
    ],
    
    'fantasy_got': [
        'A_Song_of_Ice_and_Fire', 'A_Game_of_Thrones', 'A_Clash_of_Kings',
        'A_Storm_of_Swords', 'A_Feast_for_Crows', 'A_Dance_with_Dragons',
        'Game_of_Thrones', 'House_of_the_Dragon', 'Jon_Snow_(character)',
        'Daenerys_Targaryen', 'Tyrion_Lannister', 'Cersei_Lannister', 'Jaime_Lannister',
        'Arya_Stark', 'Sansa_Stark', 'Bran_Stark', 'Ned_Stark', 'Catelyn_Stark',
        'Robb_Stark', 'Theon_Greyjoy', 'Joffrey_Baratheon', 'Stannis_Baratheon',
        'Renly_Baratheon', 'Robert_Baratheon', 'Petyr_Baelish', 'Varys_(character)',
        'Sandor_Clegane', 'Gregor_Clegane', 'Brienne_of_Tarth', 'Margaery_Tyrell',
        'Olenna_Tyrell', 'Oberyn_Martell', 'Khal_Drogo', 'Jorah_Mormont',
        'Samwell_Tarly', 'Davos_Seaworth', 'Melisandre', 'Ramsay_Bolton',
        'Westeros', 'The_Wall_(A_Song_of_Ice_and_Fire)', 'King%27s_Landing',
        'Winterfell', 'Casterly_Rock', 'Dragonstone_(Game_of_Thrones)', 'Iron_Throne_(A_Song_of_Ice_and_Fire)',
        'White_Walker', 'Dragon_(A_Song_of_Ice_and_Fire)', 'Direwolf', 'Red_Wedding',
    ],
    
    'fantasy_harry_potter': [
        'Harry_Potter', 'Harry_Potter_(character)', 'Hermione_Granger', 'Ron_Weasley',
        'Albus_Dumbledore', 'Severus_Snape', 'Lord_Voldemort', 'Rubeus_Hagrid',
        'Sirius_Black', 'Remus_Lupin', 'Minerva_McGonagall', 'Draco_Malfoy',
        'Neville_Longbottom', 'Luna_Lovegood', 'Ginny_Weasley', 'Fred_and_George_Weasley',
        'Dobby_(character)', 'Bellatrix_Lestrange', 'Harry_Potter_and_the_Philosopher%27s_Stone',
        'Harry_Potter_and_the_Chamber_of_Secrets', 'Harry_Potter_and_the_Prisoner_of_Azkaban',
        'Harry_Potter_and_the_Goblet_of_Fire', 'Harry_Potter_and_the_Order_of_the_Phoenix',
        'Harry_Potter_and_the_Half-Blood_Prince', 'Harry_Potter_and_the_Deathly_Hallows',
        'Hogwarts', 'Gryffindor', 'Slytherin', 'Hufflepuff', 'Ravenclaw',
        'Quidditch', 'Patronus_Charm', 'Horcrux', 'Deathly_Hallows', 'Elder_Wand',
        'Fantastic_Beasts_and_Where_to_Find_Them_(film)', 'Fantastic_Beasts:_The_Crimes_of_Grindelwald',
    ],
    
    'fantasy_literature': [
        'The_Chronicles_of_Narnia', 'The_Lion,_the_Witch_and_the_Wardrobe',
        'Prince_Caspian', 'The_Voyage_of_the_Dawn_Treader', 'The_Wheel_of_Time',
        'The_Eye_of_the_World', 'The_Great_Hunt', 'The_Dragon_Reborn',
        'The_Name_of_the_Wind', 'The_Kingkiller_Chronicle', 'Mistborn', 'The_Final_Empire',
        'The_Stormlight_Archive', 'The_Way_of_Kings', 'Words_of_Radiance',
        'The_Earthsea_Cycle', 'A_Wizard_of_Earthsea', 'The_Farthest_Shore',
        'The_Dark_Tower_(series)', 'The_Gunslinger', 'The_Drawing_of_the_Three',
        'The_Waste_Lands', 'Conan_the_Barbarian', 'The_Witcher', 'The_Last_Wish',
        'Sword_of_Destiny', 'Blood_of_Elves', 'American_Gods', 'Good_Omens',
        'The_Sandman_(comic_book)', 'Dragonlance', 'Forgotten_Realms',
        'The_Sword_of_Shannara', 'The_Belgariad', 'The_Riftwar_Cycle',
    ],
    
    'fantasy_authors': [
        'J._R._R._Tolkien', 'George_R._R._Martin', 'J._K._Rowling', 'C._S._Lewis',
        'Robert_Jordan', 'Brandon_Sanderson', 'Patrick_Rothfuss', 'Terry_Pratchett',
        'Neil_Gaiman', 'Terry_Brooks', 'David_Eddings', 'Raymond_E._Feist',
        'Robert_E._Howard', 'Fritz_Leiber', 'Michael_Moorcock', 'Glen_Cook',
        'Steven_Erikson', 'Joe_Abercrombie', 'Brent_Weeks', 'Brian_McClellan',
    ],
    
    'fantasy_films_tv': [
        'The_Witcher_(TV_series)', 'The_Wheel_of_Time_(TV_series)', 'Shadow_and_Bone_(TV_series)',
        'The_Magicians_(American_TV_series)', 'Once_Upon_a_Time_(TV_series)',
        'Merlin_(2008_TV_series)', 'Legend_of_the_Seeker', 'Xena:_Warrior_Princess',
        'Hercules:_The_Legendary_Journeys', 'Willow_(TV_series)', 'The_Shannara_Chronicles',
        'Conan_the_Barbarian_(1982_film)', 'Conan_the_Destroyer', 'The_Princess_Bride',
        'Stardust_(2007_film)', 'The_NeverEnding_Story', 'Labyrinth_(1986_film)',
        'The_Dark_Crystal', 'Legend_(1985_film)', 'Dragonslayer_(1981_film)',
        'Willow_(film)', 'Krull_(film)', 'Ladyhawke_(film)', 'Excalibur_(film)',
    ],
    
    # ============================================
    # COMICS: MARVEL (~500 articles)
    # ============================================
    'comics_marvel_heroes': [
        'Spider-Man', 'Peter_Parker_(Marvel_Cinematic_Universe)', 'Miles_Morales',
        'Iron_Man', 'Tony_Stark_(Marvel_Cinematic_Universe)', 'Captain_America',
        'Steve_Rogers_(Marvel_Cinematic_Universe)', 'Thor_(Marvel_Comics)',
        'Thor_(Marvel_Cinematic_Universe)', 'Hulk', 'Bruce_Banner_(Marvel_Cinematic_Universe)',
        'Black_Widow_(Marvel_Comics)', 'Natasha_Romanoff_(Marvel_Cinematic_Universe)',
        'Hawkeye_(Clint_Barton)', 'Clint_Barton_(Marvel_Cinematic_Universe)',
        'Black_Panther_(character)', 'T%27Challa_(Marvel_Cinematic_Universe)',
        'Doctor_Strange', 'Stephen_Strange_(Marvel_Cinematic_Universe)',
        'Scarlet_Witch', 'Wanda_Maximoff_(Marvel_Cinematic_Universe)',
        'Vision_(Marvel_Comics)', 'Vision_(Marvel_Cinematic_Universe)',
        'Ant-Man_(Scott_Lang)', 'Scott_Lang_(Marvel_Cinematic_Universe)',
        'Wasp_(character)', 'Captain_Marvel_(Marvel_Comics)', 'Carol_Danvers',
        'Star-Lord', 'Gamora', 'Drax_the_Destroyer', 'Rocket_Raccoon', 'Groot',
        'Wolverine_(character)', 'Cyclops_(Marvel_Comics)', 'Jean_Grey',
        'Storm_(Marvel_Comics)', 'Magneto', 'Professor_X', 'Deadpool',
        'Daredevil', 'Jessica_Jones', 'Luke_Cage', 'Iron_Fist_(character)',
        'Punisher', 'Ghost_Rider', 'Moon_Knight', 'She-Hulk', 'Ms._Marvel',
    ],
    
    'comics_marvel_villains': [
        'Thanos', 'Loki_(Marvel_Comics)', 'Ultron', 'Red_Skull', 'Green_Goblin',
        'Doctor_Doom', 'Magneto', 'Venom_(character)', 'Carnage_(character)',
        'Kingpin_(character)', 'Bullseye_(character)', 'Mysterio', 'Doctor_Octopus',
        'Sandman_(Marvel_Comics)', 'Electro_(Marvel_Comics)', 'Lizard_(character)',
        'Vulture_(Marvel_Comics)', 'Galactus', 'Apocalypse_(character)',
        'Kang_the_Conqueror', 'Dormammu', 'Hela_(character)', 'Killmonger_(character)',
        'Ronan_the_Accuser', 'Ego_the_Living_Planet', 'Abomination_(character)',
    ],
    
    'comics_marvel_teams': [
        'Avengers_(comics)', 'The_Avengers_(2012_film)', 'Avengers:_Age_of_Ultron',
        'Avengers:_Infinity_War', 'Avengers:_Endgame', 'X-Men', 'X-Men_(film_series)',
        'Fantastic_Four', 'Guardians_of_the_Galaxy_(film)', 'Guardians_of_the_Galaxy_Vol._2',
        'Guardians_of_the_Galaxy_Vol._3', 'Defenders_(comics)', 'Inhumans',
        'Eternals', 'Eternals_(film)', 'Thunderbolts', 'Young_Avengers',
        'West_Coast_Avengers', 'New_Avengers_(comics)', 'Dark_Avengers',
    ],
    
    'comics_marvel_films': [
        'Marvel_Cinematic_Universe', 'Iron_Man_(2008_film)', 'Iron_Man_2', 'Iron_Man_3',
        'Captain_America:_The_First_Avenger', 'Captain_America:_The_Winter_Soldier',
        'Captain_America:_Civil_War', 'Thor_(film)', 'Thor:_The_Dark_World',
        'Thor:_Ragnarok', 'Thor:_Love_and_Thunder', 'The_Incredible_Hulk_(film)',
        'Black_Widow_(film)', 'Black_Panther_(film)', 'Black_Panther:_Wakanda_Forever',
        'Doctor_Strange_(2016_film)', 'Doctor_Strange_in_the_Multiverse_of_Madness',
        'Spider-Man:_Homecoming', 'Spider-Man:_Far_From_Home', 'Spider-Man:_No_Way_Home',
        'Ant-Man_(film)', 'Ant-Man_and_the_Wasp', 'Ant-Man_and_the_Wasp:_Quantumania',
        'Captain_Marvel_(film)', 'The_Marvels', 'Shang-Chi_and_the_Legend_of_the_Ten_Rings',
        'Spider-Man:_Into_the_Spider-Verse', 'Spider-Man:_Across_the_Spider-Verse',
    ],
    
    'comics_marvel_tv': [
        'WandaVision', 'The_Falcon_and_the_Winter_Soldier', 'Loki_(TV_series)',
        'What_If...%3F_(TV_series)', 'Hawkeye_(2021_TV_series)', 'Moon_Knight_(miniseries)',
        'Ms._Marvel_(miniseries)', 'She-Hulk:_Attorney_at_Law', 'Secret_Invasion_(miniseries)',
        'Echo_(miniseries)', 'Agatha:_Darkhold_Diaries', 'Daredevil_(TV_series)',
        'Jessica_Jones_(TV_series)', 'Luke_Cage_(TV_series)', 'Iron_Fist_(TV_series)',
        'The_Defenders_(miniseries)', 'The_Punisher_(TV_series)', 'Agents_of_S.H.I.E.L.D.',
    ],
    
    # ============================================
    # COMICS: DC (~500 articles)
    # ============================================
    'comics_dc_heroes': [
        'Batman', 'Superman', 'Wonder_Woman', 'The_Flash_(comic_book)', 'Barry_Allen',
        'Wally_West', 'Green_Lantern', 'Hal_Jordan', 'John_Stewart_(character)',
        'Aquaman', 'Cyborg_(DC_Comics)', 'Shazam_(wizard)', 'Green_Arrow',
        'Martian_Manhunter', 'Hawkman', 'Hawkgirl', 'Zatanna', 'Constantine_(character)',
        'Nightwing', 'Robin_(character)', 'Dick_Grayson', 'Jason_Todd', 'Tim_Drake',
        'Damian_Wayne', 'Batgirl', 'Barbara_Gordon', 'Supergirl', 'Batwoman',
        'Blue_Beetle', 'Booster_Gold', 'Static_(DC_Comics)', 'Vixen_(character)',
    ],
    
    'comics_dc_villains': [
        'Joker_(character)', 'Lex_Luthor', 'Harley_Quinn', 'The_Riddler', 'Two-Face',
        'Penguin_(character)', 'Catwoman', 'Bane_(DC_Comics)', 'Ra%27s_al_Ghul',
        'Scarecrow_(DC_Comics)', 'Poison_Ivy_(character)', 'Mr._Freeze',
        'Darkseid', 'Doomsday_(DC_Comics)', 'General_Zod', 'Brainiac_(character)',
        'Reverse-Flash', 'Sinestro', 'Black_Manta', 'Cheetah_(character)',
        'Deathstroke', 'Black_Adam', 'Amanda_Waller', 'Steppenwolf_(comics)',
    ],
    
    'comics_dc_teams': [
        'Justice_League', 'Justice_League_(film)', 'Zack_Snyder%27s_Justice_League',
        'Justice_Society_of_America', 'Teen_Titans', 'Titans_(2018_TV_series)',
        'Young_Justice', 'Doom_Patrol', 'Doom_Patrol_(TV_series)', 'Suicide_Squad',
        'Suicide_Squad_(film)', 'The_Suicide_Squad_(film)', 'Birds_of_Prey_(team)',
        'Birds_of_Prey_(2020_film)', 'Legion_of_Super-Heroes', 'Justice_League_Dark',
    ],
    
    'comics_dc_films': [
        'DC_Extended_Universe', 'Man_of_Steel_(film)', 'Batman_v_Superman:_Dawn_of_Justice',
        'Wonder_Woman_(2017_film)', 'Wonder_Woman_1984', 'Aquaman_(film)',
        'Aquaman_and_the_Lost_Kingdom', 'Shazam!_(film)', 'Shazam!_Fury_of_the_Gods',
        'Black_Adam_(film)', 'The_Flash_(film)', 'Blue_Beetle_(film)',
        'The_Dark_Knight_Trilogy', 'Batman_Begins', 'The_Dark_Knight',
        'The_Dark_Knight_Rises', 'The_Batman_(film)', 'Joker_(2019_film)',
        'Joker:_Folie_à_Deux', 'Superman_(1978_film)', 'Superman_II',
        'Batman_(1989_film)', 'Batman_Returns', 'Batman_Forever', 'Batman_&_Robin',
    ],
    
    'comics_dc_tv': [
        'Arrow_(TV_series)', 'The_Flash_(2014_TV_series)', 'Supergirl_(American_TV_series)',
        'Legends_of_Tomorrow', 'Batwoman_(TV_series)', 'Black_Lightning_(TV_series)',
        'Superman_&_Lois', 'Stargirl_(TV_series)', 'Peacemaker_(TV_series)',
        'Smallville', 'Gotham_(TV_series)', 'Pennyworth_(TV_series)',
    ],
    
    # ============================================
    # COMICS: OTHER (~500 articles)
    # ============================================
    'comics_image': [
        'Spawn_(comics)', 'Spawn_(film)', 'The_Walking_Dead_(comic_book)',
        'The_Walking_Dead_(TV_series)', 'Fear_the_Walking_Dead', 'The_Walking_Dead:_World_Beyond',
        'Invincible_(comics)', 'Invincible_(TV_series)', 'Saga_(comic_book)',
        'The_Wicked_+_The_Divine', 'Paper_Girls', 'Monstress_(comics)',
        'Radiant_Black', 'Deadly_Class', 'Chew_(comics)', 'Haunt_(comics)',
    ],
    
    'comics_valiant': [
        'Valiant_Comics', 'X-O_Manowar', 'Bloodshot_(character)', 'Bloodshot_(film)',
        'Harbinger_(comics)', 'Ninjak', 'Rai_(comics)', 'Archer_&_Armstrong',
        'Faith_(character)', 'Shadowman_(comics)', 'Eternal_Warrior',
    ],
    
    'comics_indie': [
        'Hellboy', 'Hellboy_(2004_film)', 'Hellboy_II:_The_Golden_Army',
        'Hellboy_(2019_film)', 'Teenage_Mutant_Ninja_Turtles', 'Leonardo_(Teenage_Mutant_Ninja_Turtles)',
        'Donatello_(Teenage_Mutant_Ninja_Turtles)', 'Raphael_(Teenage_Mutant_Ninja_Turtles)',
        'Michelangelo_(Teenage_Mutant_Ninja_Turtles)', 'The_Mask_(comics)',
        'Sin_City', 'Sin_City_(film)', '300_(comics)', '300_(film)',
        'The_Boys_(comics)', 'The_Boys_(TV_series)', 'Watchmen', 'Watchmen_(film)',
        'Watchmen_(TV_series)', 'V_for_Vendetta', 'V_for_Vendetta_(film)',
        'Kick-Ass_(comic_book)', 'Kick-Ass_(film)', 'Scott_Pilgrim', 'Bone_(comics)',
    ],
    
    # ============================================
    # HISTORY (~1,200 articles)
    # ============================================
    'history_ancient_rome': [
        'Ancient_Rome', 'Roman_Empire', 'Roman_Republic', 'Julius_Caesar',
        'Augustus', 'Nero', 'Caligula', 'Marcus_Aurelius', 'Constantine_the_Great',
        'Cleopatra', 'Mark_Antony', 'Cicero', 'Pompey', 'Spartacus',
        'Roman_Senate', 'Roman_legion', 'Colosseum', 'Roman_Forum', 'Pantheon,_Rome',
        'Pompeii', 'Hadrian%27s_Wall', 'Roman_aqueduct', 'Gladiator', 'Praetorian_Guard',
        'Fall_of_the_Western_Roman_Empire', 'Byzantine_Empire', 'Punic_Wars',
        'Battle_of_Cannae', 'Siege_of_Alesia', 'Battle_of_Actium',
    ],
    
    'history_ancient_greece': [
        'Ancient_Greece', 'Classical_Athens', 'Sparta', 'Alexander_the_Great',
        'Pericles', 'Socrates', 'Plato', 'Aristotle', 'Pythagoras', 'Archimedes',
        'Herodotus', 'Thucydides', 'Homer', 'Hippocrates', 'Leonidas_I',
        'Battle_of_Thermopylae', 'Battle_of_Marathon', 'Battle_of_Salamis',
        'Peloponnesian_War', 'Trojan_War', 'Parthenon', 'Acropolis_of_Athens',
        'Oracle_of_Delphi', 'Olympic_Games', 'Greek_philosophy', 'Greek_mythology',
    ],
    
    'history_ancient_egypt': [
        'Ancient_Egypt', 'Pharaoh', 'Tutankhamun', 'Cleopatra', 'Ramesses_II',
        'Akhenaten', 'Nefertiti', 'Hatshepsut', 'Khufu', 'Great_Pyramid_of_Giza',
        'Sphinx', 'Valley_of_the_Kings', 'Egyptian_pyramids', 'Rosetta_Stone',
        'Egyptian_hieroglyphs', 'Mummy', 'Book_of_the_Dead', 'Egyptian_temple',
        'Battle_of_Kadesh', 'New_Kingdom_of_Egypt', 'Old_Kingdom_of_Egypt',
    ],
    
    'history_medieval': [
        'Middle_Ages', 'Medieval_warfare', 'Knight', 'Castle', 'Crusades',
        'First_Crusade', 'Third_Crusade', 'Richard_I_of_England', 'Saladin',
        'Charlemagne', 'William_the_Conqueror', 'Battle_of_Hastings',
        'Norman_conquest_of_England', 'Magna_Carta', 'Hundred_Years%27_War',
        'Battle_of_Agincourt', 'Joan_of_Arc', 'Black_Death', 'Feudalism',
        'Holy_Roman_Empire', 'Byzantine_Empire', 'Vikings', 'Viking_Age',
    ],
    
    'history_renaissance': [
        'Renaissance', 'Italian_Renaissance', 'Leonardo_da_Vinci', 'Michelangelo',
        'Raphael', 'Mona_Lisa', 'The_Last_Supper_(Leonardo)', 'David_(Michelangelo)',
        'Sistine_Chapel_ceiling', 'Niccolò_Machiavelli', 'The_Prince',
        'Galileo_Galilei', 'Johannes_Gutenberg', 'Printing_press',
        'Age_of_Discovery', 'Christopher_Columbus', 'Ferdinand_Magellan',
        'Vasco_da_Gama', 'Protestant_Reformation', 'Martin_Luther',
    ],
    
    'history_world_war_1': [
        'World_War_I', 'Trench_warfare', 'Battle_of_the_Somme', 'Battle_of_Verdun',
        'Battle_of_Passchendaele', 'Western_Front_(World_War_I)', 'Eastern_Front_(World_War_I)',
        'Treaty_of_Versailles', 'Assassination_of_Archduke_Franz_Ferdinand',
        'Russian_Revolution', 'Vladimir_Lenin', 'Bolsheviks', 'Russian_Civil_War',
        'Woodrow_Wilson', 'League_of_Nations', 'Armistice_of_11_November_1918',
    ],
    
    'history_world_war_2': [
        'World_War_II', 'Adolf_Hitler', 'Nazi_Germany', 'Winston_Churchill',
        'Franklin_D._Roosevelt', 'Joseph_Stalin', 'Benito_Mussolini',
        'Dwight_D._Eisenhower', 'George_S._Patton', 'Bernard_Montgomery',
        'Erwin_Rommel', 'Operation_Barbarossa', 'Battle_of_Stalingrad',
        'Battle_of_Britain', 'The_Blitz', 'D-Day', 'Operation_Overlord',
        'Battle_of_the_Bulge', 'Battle_of_Midway', 'Attack_on_Pearl_Harbor',
        'Atomic_bombings_of_Hiroshima_and_Nagasaki', 'Manhattan_Project',
        'Holocaust', 'Nazi_concentration_camps', 'Anne_Frank', 'Normandy_landings',
        'Battle_of_Iwo_Jima', 'Battle_of_Okinawa', 'Eastern_Front_(World_War_II)',
        'Western_Front_(World_War_II)', 'Pacific_War', 'Battle_of_Berlin',
    ],
    
    'history_cold_war': [
        'Cold_War', 'Space_Race', 'Cuban_Missile_Crisis', 'Berlin_Wall',
        'Fall_of_the_Berlin_Wall', 'Iron_Curtain', 'Korean_War', 'Vietnam_War',
        'Bay_of_Pigs_Invasion', 'Soviet_Union', 'Joseph_Stalin', 'Nikita_Khrushchev',
        'Leonid_Brezhnev', 'Mikhail_Gorbachev', 'Glasnost', 'Perestroika',
        'Dissolution_of_the_Soviet_Union', 'John_F._Kennedy', 'Ronald_Reagan',
        'NATO', 'Warsaw_Pact', 'Marshall_Plan', 'Truman_Doctrine',
    ],
    
    'history_american': [
        'American_Revolution', 'Declaration_of_Independence', 'George_Washington',
        'Thomas_Jefferson', 'Benjamin_Franklin', 'American_Civil_War',
        'Abraham_Lincoln', 'Emancipation_Proclamation', 'Battle_of_Gettysburg',
        'Ulysses_S._Grant', 'Robert_E._Lee', 'Reconstruction_era', 'Wild_West',
        'Great_Depression', 'Dust_Bowl', 'New_Deal', 'Civil_rights_movement',
        'Martin_Luther_King_Jr.', 'Rosa_Parks', 'Malcolm_X', 'Watergate_scandal',
        'September_11_attacks', 'War_on_Terror', 'Iraq_War', 'Afghanistan_War',
    ],
    
    'history_explorers': [
        'Age_of_Discovery', 'Christopher_Columbus', 'Vasco_da_Gama',
        'Ferdinand_Magellan', 'Hernán_Cortés', 'Francisco_Pizarro',
        'Marco_Polo', 'Lewis_and_Clark_Expedition', 'Ernest_Shackleton',
        'Robert_Falcon_Scott', 'Roald_Amundsen', 'Edmund_Hillary',
        'Neil_Armstrong', 'Yuri_Gagarin', 'Apollo_11', 'Space_Shuttle',
    ],
    
    'history_figures': [
        'Napoleon', 'Genghis_Khan', 'Attila', 'Hannibal', 'Sun_Tzu',
        'Confucius', 'Buddha', 'Muhammad', 'Jesus', 'Moses',
        'Elizabeth_I', 'Queen_Victoria', 'Catherine_the_Great', 'Marie_Antoinette',
        'Cleopatra', 'Helen_of_Troy', 'Boudica', 'Frederick_the_Great',
        'Peter_the_Great', 'Ivan_the_Terrible', 'Vlad_the_Impaler',
    ],
    
    # ============================================
    # RELIGION & MYTHOLOGY (~800 articles)
    # ============================================
    'religion_christianity': [
        'Christianity', 'Jesus', 'Bible', 'New_Testament', 'Old_Testament',
        'Gospel', 'Apostle', 'Paul_the_Apostle', 'Saint_Peter', 'Mary,_mother_of_Jesus',
        'Crucifixion_of_Jesus', 'Resurrection_of_Jesus', 'Easter', 'Christmas',
        'Catholic_Church', 'Pope', 'Vatican_City', 'Protestantism',
        'Martin_Luther', 'Reformation', 'Eastern_Orthodox_Church', 'Anglican_Communion',
        'Ten_Commandments', 'Lord%27s_Prayer', 'Sermon_on_the_Mount',
    ],
    
    'religion_islam': [
        'Islam', 'Muhammad', 'Quran', 'Allah', 'Five_Pillars_of_Islam',
        'Hajj', 'Ramadan', 'Mecca', 'Medina', 'Kaaba', 'Mosque',
        'Sunni_Islam', 'Shia_Islam', 'Caliphate', 'Islamic_Golden_Age',
        'Saladin', 'Ottoman_Empire', 'Sufism', 'Islamic_calendar',
    ],
    
    'religion_judaism': [
        'Judaism', 'Torah', 'Hebrew_Bible', 'Talmud', 'Rabbi',
        'Synagogue', 'Moses', 'Abraham', 'David', 'Solomon',
        'Temple_in_Jerusalem', 'Western_Wall', 'Passover', 'Hanukkah',
        'Yom_Kippur', 'Bar_and_bat_mitzvah', 'Hasidic_Judaism',
    ],
    
    'religion_eastern': [
        'Buddhism', 'Gautama_Buddha', 'Dharma', 'Karma', 'Nirvana',
        'Four_Noble_Truths', 'Noble_Eightfold_Path', 'Dalai_Lama',
        'Zen', 'Tibetan_Buddhism', 'Hinduism', 'Brahma', 'Vishnu',
        'Shiva', 'Vedas', 'Bhagavad_Gita', 'Yoga', 'Reincarnation',
        'Diwali', 'Holi', 'Sikhism', 'Guru_Nanak', 'Golden_Temple',
    ],
    
    'mythology_greek': [
        'Greek_mythology', 'Zeus', 'Hera', 'Poseidon', 'Hades',
        'Athena', 'Apollo', 'Artemis', 'Ares', 'Aphrodite',
        'Hephaestus', 'Hermes', 'Demeter', 'Dionysus', 'Hestia',
        'Persephone', 'Hades_(place)', 'Mount_Olympus', 'Titan_(mythology)',
        'Prometheus', 'Atlas_(mythology)', 'Hercules', 'Perseus',
        'Theseus', 'Jason', 'Medusa', 'Minotaur', 'Centaur',
        'Cyclops', 'Pegasus', 'Chimera_(mythology)', 'Hydra_(mythology)',
        'Cerberus', 'Pandora', 'Achilles', 'Odysseus', 'Trojan_Horse',
    ],
    
    'mythology_norse': [
        'Norse_mythology', 'Odin', 'Thor', 'Loki', 'Freya',
        'Frigg', 'Baldur', 'Týr', 'Heimdallr', 'Hel_(being)',
        'Valkyrie', 'Asgard', 'Midgard', 'Jötunheimr', 'Valhalla',
        'Yggdrasil', 'Ragnarök', 'Mjölnir', 'Fenrir', 'Jörmungandr',
        'Sleipnir', 'Bifröst', 'Einherjar', 'Norns', 'Skald',
    ],
    
    'mythology_egyptian': [
        'Egyptian_mythology', 'Ra', 'Osiris', 'Isis', 'Horus',
        'Set_(deity)', 'Anubis', 'Thoth', 'Bastet', 'Sekhmet',
        'Ptah', 'Atum', 'Nut_(goddess)', 'Geb_(god)', 'Amun',
        'Sobek', 'Egyptian_soul', 'Duat', 'Weighing_of_the_Heart',
    ],
    
    'mythology_other': [
        'Celtic_mythology', 'Mesopotamian_mythology', 'Chinese_mythology',
        'Japanese_mythology', 'Hindu_mythology', 'Aztec_mythology',
        'Maya_mythology', 'Inca_mythology', 'Slavic_mythology',
    ],
    
    # ============================================
    # TECHNOLOGY (~1,000 articles)
    # ============================================
    'tech_computers': [
        'Computer', 'Personal_computer', 'Laptop', 'Smartphone', 'Tablet_computer',
        'Central_processing_unit', 'Graphics_processing_unit', 'Random-access_memory',
        'Hard_disk_drive', 'Solid-state_drive', 'Motherboard', 'Operating_system',
        'Microsoft_Windows', 'MacOS', 'Linux', 'Unix', 'Android_(operating_system)',
        'IOS', 'Programming_language', 'Python_(programming_language)',
        'Java_(programming_language)', 'C++', 'JavaScript', 'C_(programming_language)',
        'HTML', 'CSS', 'SQL', 'Compiler', 'Algorithm', 'Data_structure',
        'Binary_number', 'Hexadecimal', 'Assembly_language', 'Machine_code',
    ],
    
    'tech_internet': [
        'Internet', 'World_Wide_Web', 'Web_browser', 'Email', 'Social_media',
        'Search_engine', 'Cloud_computing', 'Server_(computing)', 'Client–server_model',
        'HTTP', 'HTTPS', 'TCP/IP', 'Domain_Name_System', 'IP_address',
        'Router', 'Wi-Fi', '5G', 'Ethernet', 'Fiber-optic_communication',
        'Encryption', 'Cryptography', 'Cybersecurity', 'Firewall_(computing)',
        'Computer_virus', 'Malware', 'Ransomware', 'Phishing', 'VPN',
    ],
    
    'tech_companies': [
        'Apple_Inc.', 'Microsoft', 'Google', 'Amazon_(company)', 'Meta_Platforms',
        'Facebook', 'Instagram', 'WhatsApp', 'Twitter', 'X_(social_media)',
        'Tesla,_Inc.', 'SpaceX', 'IBM', 'Intel', 'AMD', 'Nvidia',
        'Samsung', 'Sony', 'Dell', 'HP_Inc.', 'Lenovo', 'Cisco_Systems',
        'Oracle_Corporation', 'Netflix', 'Adobe_Inc.', 'Salesforce',
        'PayPal', 'eBay', 'Alibaba_Group', 'Tencent', 'Baidu',
    ],
    
    'tech_ai': [
        'Artificial_intelligence', 'Machine_learning', 'Deep_learning',
        'Neural_network_(machine_learning)', 'Natural_language_processing',
        'Computer_vision', 'Robotics', 'Chatbot', 'GPT-3', 'ChatGPT',
        'DALL-E', 'Midjourney', 'Stable_Diffusion', 'Large_language_model',
        'Turing_test', 'AI_alignment', 'Artificial_general_intelligence',
    ],
    
    'tech_space': [
        'Space_exploration', 'NASA', 'International_Space_Station', 'Apollo_program',
        'Apollo_11', 'Neil_Armstrong', 'Buzz_Aldrin', 'Moon_landing',
        'Mars_rover', 'Curiosity_(rover)', 'Perseverance_(rover)', 'Opportunity_(rover)',
        'Hubble_Space_Telescope', 'James_Webb_Space_Telescope', 'Voyager_1',
        'Voyager_2', 'SpaceX', 'Elon_Musk', 'Falcon_9', 'Starship_(spacecraft)',
        'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto',
        'Sun', 'Moon', 'Milky_Way', 'Solar_System', 'Exoplanet',
    ],
    
    'tech_inventions': [
        'Telephone', 'Telegraph', 'Radio', 'Television', 'Light_bulb',
        'Electric_motor', 'Internal_combustion_engine', 'Steam_engine',
        'Printing_press', 'Camera', 'Microscope', 'Telescope', 'X-ray',
        'Transistor', 'Integrated_circuit', 'Microprocessor', 'Laser',
        'Nuclear_reactor', 'Nuclear_weapon', 'Atomic_bomb', 'Hydrogen_bomb',
    ],
    
    # ============================================
    # VIDEO GAMES (~1,500 articles)
    # ============================================
    'games_nintendo': [
        'Nintendo', 'Super_Mario', 'Mario', 'Luigi', 'Princess_Peach',
        'Bowser', 'Yoshi', 'Donkey_Kong', 'Super_Mario_Bros.', 'Super_Mario_64',
        'Super_Mario_Galaxy', 'Super_Mario_Odyssey', 'The_Legend_of_Zelda',
        'Link_(The_Legend_of_Zelda)', 'Princess_Zelda', 'Ganon',
        'The_Legend_of_Zelda:_Ocarina_of_Time', 'The_Legend_of_Zelda:_Breath_of_the_Wild',
        'The_Legend_of_Zelda:_Tears_of_the_Kingdom', 'Pokémon', 'Pikachu',
        'Pokémon_Red,_Blue,_and_Yellow', 'Pokémon_Gold_and_Silver',
        'Pokémon_Sword_and_Shield', 'Metroid', 'Samus_Aran', 'Kirby_(character)',
        'Star_Fox', 'Animal_Crossing', 'Splatoon', 'Fire_Emblem',
    ],
    
    'games_playstation': [
        'PlayStation', 'PlayStation_2', 'PlayStation_3', 'PlayStation_4',
        'PlayStation_5', 'God_of_War_(2018_video_game)', 'Kratos_(God_of_War)',
        'The_Last_of_Us', 'The_Last_of_Us_Part_II', 'Uncharted', 'Nathan_Drake_(character)',
        'Horizon_Zero_Dawn', 'Horizon_Forbidden_West', 'Spider-Man_(2018_video_game)',
        'Ghost_of_Tsushima', 'Bloodborne', 'Demon%27s_Souls', 'Gran_Turismo_(series)',
        'Final_Fantasy_VII', 'Final_Fantasy_VII_Remake', 'Ratchet_&_Clank',
    ],
    
    'games_xbox': [
        'Xbox', 'Xbox_360', 'Xbox_One', 'Xbox_Series_X_and_Series_S',
        'Halo_(franchise)', 'Master_Chief_(Halo)', 'Halo:_Combat_Evolved',
        'Halo_2', 'Halo_3', 'Halo_Infinite', 'Gears_of_War', 'Forza_(series)',
        'Fable_(video_game_series)', 'Sea_of_Thieves', 'Starfield_(video_game)',
    ],
    
    'games_franchises': [
        'Call_of_Duty', 'Call_of_Duty:_Modern_Warfare', 'Call_of_Duty:_Black_Ops',
        'Call_of_Duty:_Warzone', 'Grand_Theft_Auto', 'Grand_Theft_Auto_V',
        'Red_Dead_Redemption', 'Red_Dead_Redemption_2', 'Minecraft',
        'Fortnite', 'Roblox', 'The_Elder_Scrolls', 'The_Elder_Scrolls_V:_Skyrim',
        'Fallout_(series)', 'Fallout_3', 'Fallout_4', 'Fallout:_New_Vegas',
        'The_Witcher_(video_game_series)', 'The_Witcher_3:_Wild_Hunt',
        'Assassin%27s_Creed', 'Assassin%27s_Creed_II', 'Assassin%27s_Creed_Valhalla',
        'Dark_Souls', 'Dark_Souls_III', 'Elden_Ring', 'Sekiro:_Shadows_Die_Twice',
        'Resident_Evil', 'Resident_Evil_4', 'Resident_Evil_Village',
        'Silent_Hill', 'Metal_Gear', 'Metal_Gear_Solid', 'Death_Stranding',
    ],
    
    'games_classic': [
        'Pac-Man', 'Space_Invaders', 'Donkey_Kong_(video_game)', 'Tetris',
        'Super_Mario_Bros.', 'Sonic_the_Hedgehog', 'Street_Fighter_II',
        'Mortal_Kombat', 'Doom_(1993_video_game)', 'Quake_(video_game)',
        'Half-Life_(video_game)', 'Counter-Strike', 'Portal_(video_game)',
        'BioShock', 'System_Shock_2', 'Deus_Ex_(video_game)', 'Thief:_The_Dark_Project',
    ],
    
    'games_modern': [
        'Overwatch', 'League_of_Legends', 'Dota_2', 'Valorant',
        'Apex_Legends', 'Destiny_2', 'Tom_Clancy%27s_Rainbow_Six_Siege',
        'Battlefield_(video_game_series)', 'Battlefield_2042', 'Titanfall_2',
        'Warframe', 'Monster_Hunter:_World', 'Baldur%27s_Gate_3',
        'Cyberpunk_2077', 'Hogwarts_Legacy', 'Final_Fantasy_XVI',
    ],
    
    # ============================================
    # THEME PARKS (~500 articles)
    # ============================================
    'parks_disney_world': [
        'Walt_Disney_World', 'Magic_Kingdom', 'Epcot', 'Disney%27s_Hollywood_Studios',
        'Disney%27s_Animal_Kingdom', 'Cinderella_Castle', 'Spaceship_Earth_(Epcot)',
        'The_Haunted_Mansion', 'Pirates_of_the_Caribbean_(attraction)',
        'Big_Thunder_Mountain_Railroad', 'Space_Mountain', 'Splash_Mountain',
        'Avatar_Flight_of_Passage', 'Star_Wars:_Galaxy%27s_Edge',
        'Star_Wars:_Rise_of_the_Resistance', 'Millennium_Falcon:_Smugglers_Run',
        'Guardians_of_the_Galaxy:_Cosmic_Rewind', 'TRON_Lightcycle_/_Run',
        'Seven_Dwarfs_Mine_Train', 'Expedition_Everest', 'Kilimanjaro_Safaris',
    ],
    
    'parks_disneyland': [
        'Disneyland', 'Disney_California_Adventure', 'Sleeping_Beauty_Castle',
        'Matterhorn_Bobsleds', 'Indiana_Jones_Adventure', 'Star_Tours',
        'Radiator_Springs_Racers', 'Guardians_of_the_Galaxy_–_Mission:_Breakout!',
        'Incredicoaster', 'Soarin%27', 'Toy_Story_Midway_Mania!',
    ],
    
    'parks_universal': [
        'Universal_Studios_Hollywood', 'Universal_Orlando_Resort',
        'Universal_Studios_Florida', 'Islands_of_Adventure', 'Universal%27s_Volcano_Bay',
        'The_Wizarding_World_of_Harry_Potter', 'Harry_Potter_and_the_Forbidden_Journey',
        'Hagrid%27s_Magical_Creatures_Motorbike_Adventure', 'The_Amazing_Adventures_of_Spider-Man',
        'Jurassic_World_VelociCoaster', 'Jurassic_Park_River_Adventure',
        'Revenge_of_the_Mummy_(roller_coaster)', 'Transformers:_The_Ride_3D',
        'Harry_Potter_and_the_Escape_from_Gringotts', 'Hollywood_Rip_Ride_Rockit',
        'The_Incredible_Hulk_Coaster', 'Doctor_Doom%27s_Fearfall',
        'Skull_Island:_Reign_of_Kong', 'King_Kong_(Universal_Studios_Hollywood)',
    ],
    
    'parks_other': [
        'Six_Flags', 'Cedar_Point', 'Busch_Gardens', 'SeaWorld', 'Knott%27s_Berry_Farm',
        'Dollywood', 'Hersheypark', 'Kings_Island', 'Carowinds', 'Silver_Dollar_City',
        'Europa-Park', 'Alton_Towers', 'Legoland', 'Tokyo_Disneyland', 'Disneyland_Paris',
    ],
    
    'parks_attractions': [
        'Roller_coaster', 'Steel_Vengeance', 'Fury_325', 'Millennium_Force',
        'Top_Thrill_Dragster', 'Kingda_Ka', 'Formula_Rossa', 'The_Smiler',
        'X2_(roller_coaster)', 'Twisted_Colossus', 'Steel_Dragon_2000',
        'Log_flume_(ride)', 'Drop_tower', 'Ferris_wheel', 'Carousel',
    ],
    
    'parks_imagineers': [
        'Walt_Disney', 'Walt_Disney_Imagineering', 'Disneyland_Railroad',
        'Disney_Monorail_System', 'PeopleMover', 'Skyway_(Disney)', 'Audio-Animatronics',
    ],
    
    # ============================================
    # POP CULTURE & ENTERTAINMENT (~700 articles)
    # ============================================
    'popculture_films': [
        'The_Shawshank_Redemption', 'The_Godfather', 'The_Godfather_Part_II',
        'Pulp_Fiction', 'The_Dark_Knight', 'Fight_Club', 'Forrest_Gump',
        'Goodfellas', 'The_Matrix', 'Inception', 'Interstellar_(film)',
        'Parasite_(2019_film)', 'Schindler%27s_List', 'The_Silence_of_the_Lambs_(film)',
        'Saving_Private_Ryan', 'The_Green_Mile_(film)', 'Se7en', 'The_Usual_Suspects',
        'Memento_(film)', 'The_Prestige_(film)', 'Gladiator_(2000_film)',
        'Braveheart', 'The_Departed', 'No_Country_for_Old_Men', 'There_Will_Be_Blood',
    ],
    
    'popculture_tv': [
        'Breaking_Bad', 'The_Sopranos', 'The_Wire', 'Mad_Men', 'True_Detective',
        'Better_Call_Saul', 'Fargo_(TV_series)', 'Sherlock_(TV_series)',
        'Westworld_(TV_series)', 'Succession_(TV_series)', 'The_Boys_(TV_series)',
        'The_Mandalorian', 'Yellowstone_(American_TV_series)', 'House_of_the_Dragon',
        'The_Last_of_Us_(TV_series)', 'Andor_(TV_series)', 'Wednesday_(TV_series)',
        'Stranger_Things', 'The_Crown_(TV_series)', 'Bridgerton', 'Squid_Game',
    ],
    
    'popculture_directors': [
        'Steven_Spielberg', 'Martin_Scorsese', 'Quentin_Tarantino', 'Christopher_Nolan',
        'Stanley_Kubrick', 'Alfred_Hitchcock', 'Francis_Ford_Coppola',
        'Ridley_Scott', 'James_Cameron', 'George_Lucas', 'Peter_Jackson',
        'Denis_Villeneuve', 'Guillermo_del_Toro', 'Wes_Anderson', 'Paul_Thomas_Anderson',
        'David_Fincher', 'Darren_Aronofsky', 'The_Coen_Brothers', 'Bong_Joon-ho',
    ],
    
    'popculture_animation': [
        'Pixar', 'Toy_Story', 'Finding_Nemo', 'The_Incredibles', 'Up_(2009_film)',
        'WALL-E', 'Inside_Out_(2015_film)', 'Coco_(2017_film)', 'Soul_(2020_film)',
        'Disney_Animation', 'The_Lion_King', 'Beauty_and_the_Beast_(1991_film)',
        'Aladdin_(1992_Disney_film)', 'Frozen_(2013_film)', 'Moana_(2016_film)',
        'Encanto', 'Zootopia', 'Big_Hero_6_(film)', 'Wreck-It_Ralph',
        'Studio_Ghibli', 'Spirited_Away', 'My_Neighbor_Totoro', 'Princess_Mononoke',
        'Howl%27s_Moving_Castle_(film)', 'Hayao_Miyazaki', 'DreamWorks_Animation',
        'Shrek', 'Kung_Fu_Panda', 'How_to_Train_Your_Dragon_(film)',
    ],
    
    'popculture_music': [
        'The_Beatles', 'Led_Zeppelin', 'Pink_Floyd', 'Queen_(band)',
        'The_Rolling_Stones', 'David_Bowie', 'Michael_Jackson', 'Prince_(musician)',
        'Madonna', 'Elvis_Presley', 'Bob_Dylan', 'Jimi_Hendrix',
        'Nirvana_(band)', 'Radiohead', 'Metallica', 'AC/DC', 'Iron_Maiden',
        'Black_Sabbath', 'Guns_N%27_Roses', 'U2', 'Coldplay', 'Linkin_Park',
    ],
    
    # ============================================
    # PRO WRESTLING (~800 articles)
    # ============================================
    'wrestling_wwe_legends': [
        'WWE', 'World_Wrestling_Entertainment', 'Hulk_Hogan', 'The_Undertaker',
        'Stone_Cold_Steve_Austin', 'The_Rock_(Dwayne_Johnson)', 'Shawn_Michaels',
        'Bret_Hart', 'Ric_Flair', 'Macho_Man_Randy_Savage', 'Ultimate_Warrior',
        'Andre_the_Giant', 'Jake_Roberts', 'Roddy_Piper', 'Big_Van_Vader',
        'Yokozuna_(wrestler)', 'Lex_Luger', 'Sting_(wrestler)', 'Goldberg_(wrestler)',
        'Eddie_Guerrero', 'Chris_Benoit', 'Kurt_Angle', 'Brock_Lesnar',
        'John_Cena', 'Batista_(wrestler)', 'Rey_Mysterio', 'Edge_(wrestler)',
        'Christian_(wrestler)', 'Chris_Jericho', 'CM_Punk', 'Daniel_Bryan',
    ],
    
    'wrestling_wwe_current': [
        'Roman_Reigns', 'Seth_Rollins', 'Cody_Rhodes', 'Drew_McIntyre',
        'Bobby_Lashley', 'Randy_Orton', 'AJ_Styles', 'Kevin_Owens',
        'Sami_Zayn', 'Finn_Bálor', 'Damian_Priest', 'Rhea_Ripley',
        'Becky_Lynch', 'Charlotte_Flair', 'Bianca_Belair', 'Bayley_(wrestler)',
        'Asuka_(wrestler)', 'Sasha_Banks', 'Alexa_Bliss', 'Liv_Morgan',
        'LA_Knight', 'Gunther_(wrestler)', 'Sheamus', 'Riddle_(wrestler)',
    ],
    
    'wrestling_wcw': [
        'World_Championship_Wrestling', 'WCW', 'Monday_Night_Wars', 'Eric_Bischoff',
        'New_World_Order_(professional_wrestling)', 'Hollywood_Hogan', 'Kevin_Nash',
        'Scott_Hall', 'Diamond_Dallas_Page', 'Booker_T_(wrestler)', 'Scott_Steiner',
        'Rick_Steiner', 'Lex_Luger', 'Sid_Vicious_(wrestler)', 'Big_Show',
        'Chris_Benoit', 'Eddie_Guerrero', 'Dean_Malenko', 'Perry_Saturn',
        'Rey_Mysterio', 'Juventud_Guerrera', 'Psychosis_(wrestler)', 'Último_Dragón',
    ],
    
    'wrestling_ecw': [
        'Extreme_Championship_Wrestling', 'ECW', 'Paul_Heyman', 'Tommy_Dreamer',
        'The_Sandman_(wrestler)', 'Raven_(wrestler)', 'Sabu_(wrestler)',
        'Rob_Van_Dam', 'Taz_(wrestler)', 'The_Dudley_Boyz', 'Bubba_Ray_Dudley',
        'D-Von_Dudley', 'Rhyno', 'Spike_Dudley', 'Shane_Douglas',
    ],
    
    'wrestling_aew': [
        'All_Elite_Wrestling', 'AEW', 'Tony_Khan', 'Cody_Rhodes', 'The_Young_Bucks',
        'Kenny_Omega', 'Jon_Moxley', 'Chris_Jericho', 'CM_Punk', 'Bryan_Danielson',
        'Adam_Cole', 'MJF_(wrestler)', 'Jade_Cargill', 'Britt_Baker',
        'Thunder_Rosa', 'Hangman_Adam_Page', 'Orange_Cassidy', 'Darby_Allin',
        'Sting_(wrestler)', 'Samoa_Joe', 'Will_Ospreay', 'Mercedes_Moné',
    ],
    
    'wrestling_international': [
        'New_Japan_Pro-Wrestling', 'NJPW', 'Kazuchika_Okada', 'Hiroshi_Tanahashi',
        'Shinsuke_Nakamura', 'Tomohiro_Ishii', 'Tetsuya_Naito', 'Will_Ospreay',
        'Zack_Sabre_Jr.', 'AAA_(wrestling_promotion)', 'Lucha_Libre_AAA_Worldwide',
        'Lucha_libre', 'Rey_Mysterio', 'Psicosis_(wrestler)', 'Impact_Wrestling',
        'TNA_(wrestling_promotion)', 'Kurt_Angle', 'AJ_Styles', 'Samoa_Joe',
    ],
    
    'wrestling_families': [
        'The_Hart_Family', 'Bret_Hart', 'Owen_Hart', 'British_Bulldog',
        'Jim_Neidhart', 'Natalya_Neidhart', 'Tyson_Kidd', 'The_McMahon_Family',
        'Vince_McMahon', 'Shane_McMahon', 'Stephanie_McMahon', 'Triple_H',
        'The_Rock_(Dwayne_Johnson)', 'Roman_Reigns', 'The_Usos', 'Rikishi',
        'Yokozuna_(wrestler)', 'Umaga_(wrestler)', 'The_Guerrero_Family',
        'Eddie_Guerrero', 'Chavo_Guerrero_Jr.', 'Vickie_Guerrero',
        'The_Von_Erich_Family', 'Fritz_Von_Erich', 'Kerry_Von_Erich',
    ],
    
    'wrestling_stables': [
        'D-Generation_X', 'Triple_H', 'Shawn_Michaels', 'New_World_Order_(professional_wrestling)',
        'The_Four_Horsemen_(professional_wrestling)', 'Ric_Flair', 'Arn_Anderson',
        'Evolution_(professional_wrestling)', 'The_Shield_(professional_wrestling)',
        'Roman_Reigns', 'Seth_Rollins', 'Dean_Ambrose', 'The_Wyatt_Family',
        'Bray_Wyatt', 'Erick_Rowan', 'Luke_Harper', 'Braun_Strowman',
        'The_Bloodline_(professional_wrestling)', 'The_Bullet_Club', 'Judgment_Day_(professional_wrestling)',
    ],

    'wrestling_terms': [
        'Professional_wrestling', 'Kayfabe', 'Heel_(professional_wrestling)',
        'Face_(professional_wrestling)', 'Finishing_move', 'Suplex', 'Powerbomb',
        'Piledriver_(professional_wrestling)', 'DDT_(professional_wrestling)',
        'Stone_Cold_Stunner', 'Rock_Bottom', 'People%27s_Elbow', 'Tombstone_Piledriver',
        'Spear_(professional_wrestling)', 'Sweet_Chin_Music', 'Figure-four_leglock',
        '619_(wrestling_move)', 'RKO_(wrestling_move)', 'F-5_(wrestling_move)',
    ],
}
# Fun Facts Article Lists - ~200 Fascinating Articles
FUNFACTS_ARTICLES = {
    'funfacts_weird_history': [
        'The_Great_Emu_War', 'Dancing_Plague_of_1518', 'London_Beer_Flood',
        'War_of_the_Bucket', 'Cadaver_Synod', 'Defenestrations_of_Prague',
        'Great_Molasses_Flood', 'Night_of_the_Big_Wind', 'Year_Without_a_Summer',
        'Tunguska_event', 'Dyatlov_Pass_incident', 'Mary_Celeste',
        'Kentucky_meat_shower', 'Valentich_disappearance', 'Mad_Honey_Disease',
    ],

    'funfacts_unusual_animals': [
        'Tardigrade', 'Mantis_shrimp', 'Turritopsis_dohrnii', 'Axolotl',
        'Platypus', 'Blobfish', 'Aye-aye', 'Narwhal', 'Pangolin',
        'Okapi', 'Star-nosed_mole', 'Naked_mole-rat', 'Goblin_shark',
        'Vampire_squid', 'Giant_isopod', 'Pistol_shrimp', 'Mimic_octopus',
        'Glass_frog', 'Purple_frog', 'Hercules_beetle', 'Pink_fairy_armadillo',
        'Leafy_seadragon', 'Honey_badger', 'Shoebill', 'Kakapo',
    ],

    'funfacts_strange_science': [
        'Quantum_entanglement', 'Schrödinger%27s_cat', 'Double-slit_experiment',
        'Fermi_paradox', 'Hawking_radiation', 'Antimatter', 'Dark_matter',
        'Graphene', 'Aerogel', 'Superfluid', 'Bose–Einstein_condensate',
        'Ferrofluid', 'Leidenfrost_effect', 'Mpemba_effect',
        'Sonoluminescence', 'Ball_lightning', 'Perpetual_motion',
    ],

    'funfacts_bizarre_phenomena': [
        'Raining_animals', 'Red_rain_in_Kerala', 'Star_jelly',
        'Earthquake_light', 'Will-o%27-the-wisp', 'St._Elmo%27s_fire',
        'Sun_dog', 'Light_pillar', 'Fata_Morgana_(mirage)', 'Green_flash',
        'Moonbow', 'Noctilucent_cloud', 'Fallstreak_hole', 'Morning_Glory_cloud',
    ],

    'funfacts_world_records': [
        'Mount_Everest', 'Mariana_Trench', 'Blue_whale', 'Peregrine_falcon',
        'Cheetah', 'General_Sherman_(tree)', 'Burj_Khalifa', 'Great_Wall_of_China',
        'Three_Gorges_Dam', 'Golden_Gate_Bridge', 'Channel_Tunnel',
    ],

    'funfacts_extinct_creatures': [
        'Dodo', 'Thylacine', 'Woolly_mammoth', 'Smilodon', 'Irish_elk',
        'Tyrannosaurus', 'Velociraptor', 'Triceratops', 'Pteranodon',
        'Megalodon', 'Anomalocaris', 'Trilobite',
    ],

    'funfacts_weird_food': [
        'Hákarl', 'Surströmming', 'Casu_martzu', 'Century_egg', 'Balut',
        'Fugu', 'Durian', 'Ghost_pepper', 'Carolina_Reaper', 'Miracle_fruit',
    ],

    'funfacts_human_oddities': [
        'Synesthesia', 'Photographic_memory', 'Savant_syndrome', 'Tetrachromacy',
        'Absolute_pitch', 'ASMR', 'Phantom_limb', 'Heterochromia',
        'Hypertrichosis', 'Dermatographia',
    ],
}

# Trivia Article Lists - ~500 Fun Trivia Topics
TRIVIA_ARTICLES = {
    'trivia_movies': [
        'Citizen_Kane', 'The_Godfather', 'Casablanca', 'Gone_with_the_Wind',
        'The_Wizard_of_Oz', 'Star_Wars', 'Jaws_(film)', 'E.T._the_Extra-Terrestrial',
        'Jurassic_Park_(film)', 'Titanic_(1997_film)', 'Avatar_(2009_film)',
        'The_Lord_of_the_Rings', 'Harry_Potter', 'Marvel_Cinematic_Universe',
        'James_Bond', 'Indiana_Jones', 'Pirates_of_the_Caribbean',
        'Toy_Story', 'Finding_Nemo', 'The_Lion_King', 'Frozen_(2013_film)',
    ],
    
    'trivia_music': [
        'The_Beatles', 'Elvis_Presley', 'Michael_Jackson', 'Madonna',
        'Queen_(band)', 'Led_Zeppelin', 'Pink_Floyd', 'The_Rolling_Stones',
        'AC/DC', 'Metallica', 'Nirvana_(band)', 'Bob_Dylan', 'David_Bowie',
        'Prince_(musician)', 'Whitney_Houston', 'Beyoncé', 'Taylor_Swift',
        'Ed_Sheeran', 'BTS', 'Gangnam_Style',
    ],
    
    'trivia_tv_shows': [
        'Friends', 'Seinfeld', 'The_Simpsons', 'Game_of_Thrones',
        'Breaking_Bad', 'The_Sopranos', 'The_Wire', 'Mad_Men',
        'Stranger_Things', 'The_Office_(American_TV_series)', 'Parks_and_Recreation',
        'Saturday_Night_Live', 'The_Tonight_Show', 'Sesame_Street',
        'Mister_Rogers%27_Neighborhood', 'Doctor_Who', 'Monty_Python',
    ],
    
    'trivia_sports': [
        'Olympic_Games', 'FIFA_World_Cup', 'Super_Bowl', 'World_Series',
        'Stanley_Cup', 'Wimbledon', 'Tour_de_France', 'Boston_Marathon',
        'Muhammad_Ali', 'Michael_Jordan', 'Babe_Ruth', 'Pelé',
        'Usain_Bolt', 'Michael_Phelps', 'Serena_Williams', 'Tiger_Woods',
        'Lionel_Messi', 'Cristiano_Ronaldo', 'Tom_Brady',
    ],
    
    'trivia_video_games': [
        'Super_Mario', 'The_Legend_of_Zelda', 'Pokémon', 'Minecraft',
        'Tetris', 'Pac-Man', 'Space_Invaders', 'Donkey_Kong',
        'Sonic_the_Hedgehog', 'Street_Fighter', 'Final_Fantasy',
        'Grand_Theft_Auto', 'Call_of_Duty', 'Fortnite', 'World_of_Warcraft',
        'The_Sims', 'Angry_Birds', 'Candy_Crush_Saga',
    ],
    
    'trivia_food_drinks': [
        'Pizza', 'Hamburger', 'Hot_dog', 'Sandwich', 'Sushi', 'Taco',
        'French_fries', 'Ice_cream', 'Chocolate', 'Coffee', 'Tea',
        'Coca-Cola', 'Pepsi', 'McDonald%27s', 'Starbucks', 'KFC',
        'Champagne', 'Whisky', 'Beer', 'Wine', 'Vodka',
    ],
    
    'trivia_landmarks': [
        'Eiffel_Tower', 'Statue_of_Liberty', 'Big_Ben', 'Colosseum',
        'Taj_Mahal', 'Great_Pyramid_of_Giza', 'Machu_Picchu', 'Christ_the_Redeemer',
        'Sydney_Opera_House', 'Leaning_Tower_of_Pisa', 'Mount_Rushmore',
        'Space_Needle', 'CN_Tower', 'Empire_State_Building',
    ],
    
    'trivia_technology': [
        'iPhone', 'Google', 'Facebook', 'Amazon_(company)', 'Microsoft',
        'Apple_Inc.', 'Tesla,_Inc.', 'SpaceX', 'Twitter', 'YouTube',
        'Wikipedia', 'Internet', 'World_Wide_Web', 'Email', 'Smartphone',
        'Personal_computer', 'Laptop', 'Tablet_computer', 'Video_game_console',
    ],
    
    'trivia_countries': [
        'United_States', 'China', 'Russia', 'United_Kingdom', 'France',
        'Germany', 'Japan', 'India', 'Brazil', 'Canada', 'Australia',
        'Mexico', 'Italy', 'Spain', 'South_Korea', 'Netherlands',
        'Switzerland', 'Sweden', 'Norway', 'Denmark', 'Finland',
    ],
    
    'trivia_famous_people': [
        'Abraham_Lincoln', 'George_Washington', 'Winston_Churchill',
        'Mahatma_Gandhi', 'Martin_Luther_King_Jr.', 'Nelson_Mandela',
        'Albert_Einstein', 'Isaac_Newton', 'Leonardo_da_Vinci',
        'William_Shakespeare', 'Charles_Darwin', 'Marie_Curie',
        'Steve_Jobs', 'Bill_Gates', 'Elon_Musk', 'Mark_Zuckerberg',
    ],
}

# Unsolved Mysteries Article Lists - Conspiracy Theories & Fringe Ideas (~400 articles)
MYSTERIES_ARTICLES = {
    'mysteries_alternative_history': [
        'Tartary', 'Mud_flood', 'Phantom_time_hypothesis',
        'Atlantis', 'Lemuria', 'Ancient_astronauts', 'Ancient_Aliens',
        'Nazca_Lines', 'Piri_Reis_map', 'Antikythera_mechanism',
        'Baghdad_Battery', 'Göbekli_Tepe', 'Pumapunku',
    ],
    
    'mysteries_flat_hollow_earth': [
        'Flat_Earth', 'Modern_flat_Earth_beliefs', 'Flat_Earth_Society',
        'Hollow_Earth', 'Agartha', 'Shambhala', 'Antarctica',
        'Firmament', 'Geocentric_model',
    ],
    
    'mysteries_secret_societies': [
        'Illuminati', 'New_World_Order_(conspiracy_theory)',
        'Freemason', 'Knights_Templar', 'Skull_and_Bones',
        'Bohemian_Grove', 'Bilderberg_Meeting', 'Rothschild_family',
    ],
    
    'mysteries_government_coverups': [
        'Area_51', 'Roswell_incident', 'Project_Blue_Book',
        'Majestic_12', 'Men_in_black', 'HAARP',
        'MKUltra', 'JFK_assassination', 'Operation_Paperclip',
    ],
    
    'mysteries_moon_space': [
        'Moon_landing_conspiracy_theories', 'Apollo_program',
        'Stanley_Kubrick', 'Van_Allen_radiation_belt', 'Apollo_11',
    ],
    
    'mysteries_alien_reptilian': [
        'Reptilian_conspiracy_theory', 'David_Icke', 'Annunaki',
        'Nephilim', 'Zecharia_Sitchin', 'Nibiru_cataclysm',
        'Grey_alien', 'Nordic_aliens', 'Abduction_phenomenon',
    ],
    
    'mysteries_matrix_simulation': [
        'Simulation_hypothesis', 'Simulated_reality', 'The_Matrix',
        'Mandela_effect', 'Déjà_vu', 'Glitch_in_the_Matrix',
    ],
    
    'mysteries_chemtrails': [
        'Chemtrail_conspiracy_theory', 'Contrail', 'Cloud_seeding',
        'Weather_modification', 'HAARP_conspiracy_theories',
        'Geoengineering', 'Climate_engineering',
    ],
    
    'mysteries_cryptids': [
        'Bigfoot', 'Yeti', 'Loch_Ness_Monster', 'Chupacabra',
        'Mothman', 'Jersey_Devil', 'Thunderbird_(cryptozoology)',
    ],
    
    'mysteries_paranormal': [
        'Ghost', 'Poltergeist', 'Shadow_person', 'Ouija',
        'Near-death_experience', 'Astral_projection', 'Remote_viewing',
        'Telepathy', 'Precognition', 'Psychokinesis',
    ],
}
